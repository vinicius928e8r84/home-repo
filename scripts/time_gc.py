import os
import re
import shlex
import subprocess
import sys

Fail = None
crew = None

HORAS = 6
INTERVALO = 3600
LIMITE_DA_LEITURA = 60
EM_CURSO = {}
PROVA = re.compile(r"Chrome for Testing|chrome-headless-shell|/ms-playwright/")
DO_DONO = (("Anki", re.compile(r"(?i)anki|\baqt\b")), ("CloakBrowser", re.compile(r"(?i)cloak")))
COMANDO_MAXIMO = 160

LISTAR = r'''echo '##procs'; ps -A -o pid= -o etime= -o args=
echo '##porta'; { lsof -nP -t -iTCP:8766 -sTCP:LISTEN 2>/dev/null || ss -Hltnp 'sport = :8766' 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2; }
echo '##travas'; %s
true
'''
TRAVAS = {
    "vps": r'''if saida=$(lslocks -n -r -o PID,MODE,PATH 2>&1); then
  printf '%s\n' "$saida" | grep -E '/crew-state/(e2e|mac)\.lock$' | while read p m c; do case "$m" in *'*') ;; *) echo "$p|$(ps -o etime= -p "$p" | tr -d ' ')|$c";; esac; done
else echo '##erro'; echo "lslocks falhou: $saida"; fi''',
    "mac": r'''f=%s
if [ -e "$f" ]; then
  saida=$(lsof -w -t "$f" 2>&1); rc=$?
  if [ "$rc" -eq 0 ] || { [ "$rc" -eq 1 ] && [ -z "$saida" ]; }; then
    for p in $saida; do echo "$p|$(ps -o etime= -p "$p" | tr -d ' ')|$f"; done
  else echo '##erro'; echo "lsof falhou ($rc): $saida"; fi
fi''',
}
MATAR = "kill -TERM %s 2>/dev/null; sleep 3; kill -KILL %s 2>/dev/null; true\n"


def recursos():
    return crew.module("time_recursos")


def script(maquina):
    if maquina == "mac":
        trava = recursos().TRAVA_DO_MAC_NO_MAC
        return LISTAR % (TRAVAS["mac"] % shlex.quote(trava))
    return LISTAR % TRAVAS["vps"]


def maquinas():
    return {"vps": ["vps", "mac"]}.get(recursos().aqui(), [])


def rodar_aqui(texto):
    try:
        feito = subprocess.run(["sh", "-s"], input=texto, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=LIMITE_DA_LEITURA)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("gc", str(e)) from e
    if feito.returncode != 0:
        raise Fail("gc", (feito.stderr or feito.stdout).strip() or "exit %d" % feito.returncode)
    return feito.stdout


def rodar(maquina, texto):
    if maquina == recursos().aqui():
        return rodar_aqui(texto)
    return crew.module("time_remote").ssh(recursos().HOSPEDEIRO[maquina], "sh -s", "gc", stdin=texto)


def ler(maquina):
    return rodar(maquina, script(maquina))


def matar(maquina, pids):
    lista = " ".join(str(pid) for pid in pids)
    rodar(maquina, MATAR % (lista, lista))


def processo(linha):
    pid, tempo, comando = (linha.strip().split(None, 2) + ["", ""])[:3]
    return dict(pid=int(pid), ha_s=recursos().segundos(tempo), comando=comando)


def trava(linha):
    pid, tempo, caminho = linha.split("|", 2)
    return dict(pid=int(pid), ha_s=recursos().segundos(tempo), caminho=caminho, mac=caminho.endswith("mac.lock"))


def entender(texto):
    achadas = recursos().secoes(texto)
    if "erro" in achadas:
        raise Fail("gc", "não li quem tem a trava, nada foi morto: " + " ".join(achadas["erro"]))
    return dict(procs=[processo(linha) for linha in achadas.get("procs", [])],
                porta={int(linha) for linha in achadas.get("porta", []) if linha.strip().isdigit()},
                travas=[trava(linha) for linha in achadas.get("travas", [])])


def poupado(p, lido, travas):
    if p["pid"] in lido["porta"]:
        return "escuta na porta 8766"
    dono = next((nome for nome, padrao in DO_DONO if padrao.search(p["comando"])), None)
    if dono:
        return "parece o %s do Dono" % dono
    if any(t["pid"] == p["pid"] for t in travas):
        return "tem a trava %s" % next(t["caminho"] for t in travas if t["pid"] == p["pid"])
    abertas = [t for t in travas if t["ha_s"] is None or p["ha_s"] <= t["ha_s"]]
    if abertas:
        return "abriu depois que o pid %d pegou a trava %s" % (abertas[0]["pid"], abertas[0]["caminho"])
    return None


def resumo(p, **extra):
    return dict(pid=p["pid"], ha_s=p["ha_s"], comando=p["comando"][:COMANDO_MAXIMO], **extra)


def escolher(lido, travas, horas):
    sobras, poupados = [], []
    for p in lido["procs"]:
        if not PROVA.search(p["comando"]) or p["ha_s"] is None or p["ha_s"] < horas * 3600:
            continue
        motivo = poupado(p, lido, travas)
        if motivo:
            poupados.append(resumo(p, motivo=motivo))
        else:
            sobras.append(resumo(p))
    return sobras, poupados


def travas_de(maquina, lidos):
    if maquina != "mac":
        return lidos[maquina]["travas"]
    if "vps" not in lidos:
        return None
    return lidos["mac"]["travas"] + [t for t in lidos["vps"]["travas"] if t["mac"]]


def limpar_maquina(maquina, lidos, horas, ver):
    travas = travas_de(maquina, lidos)
    if travas is None:
        return dict(erro="sem a leitura da VPS não sei quem tem a trava do Mac lá; nada foi morto")
    sobras, poupados = escolher(lidos[maquina], travas, horas)
    if sobras and not ver:
        try:
            matar(maquina, [p["pid"] for p in sobras])
        except (Fail, OSError) as e:
            return dict(erro=getattr(e, "error", str(e)), sobras=sobras, poupados=poupados)
    return dict(mortos=sobras, poupados=poupados)


def limpar_processos(horas, ver, so=None):
    lidos, saida = {}, {}
    for maquina in maquinas():
        try:
            lidos[maquina] = entender(ler(maquina))
        except (Fail, OSError, ValueError) as e:
            saida[maquina] = dict(erro=getattr(e, "error", str(e)))
    for maquina in lidos:
        if not so or maquina == so:
            saida[maquina] = limpar_maquina(maquina, lidos, horas, ver)
    return saida


def dentro(caminho, pasta):
    caminho, pasta = crew.posix(caminho).rstrip("/"), crew.posix(pasta).rstrip("/")
    return caminho == pasta or caminho.startswith(pasta + "/")


def painel_sobrando(meta, abertos):
    painel = meta.get("pane")
    if not painel or painel in {m.get("pane") for m in abertos}:
        return False
    info = crew.pane_info(painel) or {}
    return bool(info.get("cwd")) and dentro(info["cwd"], meta["worktree"])


def branch_da_pasta(pasta):
    feito = subprocess.run(["git", "-C", pasta, "rev-parse", "--show-toplevel", "--abbrev-ref", "HEAD"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    linhas = feito.stdout.split()
    if feito.returncode != 0 or len(linhas) != 2 or crew.posix(linhas[0]) != crew.posix(pasta):
        return None
    return linhas[1]


def saida_do_git(pasta, *args):
    feito = subprocess.run(["git", "-C", pasta, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return feito.stdout.strip() if feito.returncode == 0 else None


def trabalho_na_pasta(pasta, branch):
    if branch_da_pasta(pasta) != branch:
        return "não é um repositório git na branch %s" % branch
    if saida_do_git(pasta, "status", "--porcelain") != "":
        return "tem mudança sem commit"
    if saida_do_git(pasta, "rev-list", "HEAD", "--not", "--remotes") != "":
        return "tem commit não empurrado"
    return None


def pasta_sobrando(meta, abertos):
    pasta = meta.get("worktree")
    return bool(pasta) and os.path.isdir(pasta) and not any(dentro(pasta, m["worktree"]) or dentro(m["worktree"], pasta) for m in abertos)


def cuidar_da_pasta(meta, ver, feito):
    motivo = trabalho_na_pasta(meta["worktree"], meta["branch"])
    if motivo:
        feito["notas"].append("pasta %s de %s fica: %s" % (crew.posix(meta["worktree"]), meta["name"], motivo))
    else:
        apagar_pasta(meta, ver, feito)


def fechar_painel(meta, ver, feito):
    if ver:
        feito["paineis"].append(dict(worker=meta["name"], pane=meta["pane"]))
        return
    try:
        crew.herdr("gc", "pane", "close", meta["pane"])
        feito["paineis"].append(dict(worker=meta["name"], pane=meta["pane"]))
    except Fail as e:
        feito["notas"].append("painel %s de %s: %s" % (meta["pane"], meta["name"], e.error))


def apagar_pasta(meta, ver, feito):
    if not ver:
        crew.drop_folder(meta, feito["notas"])
    if ver or not os.path.exists(meta["worktree"]):
        feito["pastas"].append(dict(worker=meta["name"], pasta=crew.posix(meta["worktree"])))


def limpar_workers(ver):
    abertos = crew.workers()
    feito = dict(paineis=[], pastas=[], notas=[])
    for meta in crew.workers(True):
        if not meta.get("closed") or meta.get("host"):
            continue
        if painel_sobrando(meta, abertos):
            fechar_painel(meta, ver, feito)
        if pasta_sobrando(meta, abertos):
            cuidar_da_pasta(meta, ver, feito)
    return feito


def comando(a):
    processos = limpar_processos(a.horas, a.ver, getattr(a, "maquina", None))
    return dict(ok=True, horas=a.horas, ver=a.ver, processos=processos, **limpar_workers(a.ver))


def disparar():
    os.makedirs(crew.STATE, exist_ok=True)
    comando_do_crew = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "time_cli.py"), "gc"]
    extra = dict(creationflags=0x08000000 | 0x00000200) if os.name == "nt" else dict(start_new_session=True)
    with open(os.path.join(crew.STATE, "gc.log"), "w", encoding="utf-8") as log:
        return subprocess.Popen(comando_do_crew, cwd=crew.ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **extra)


def refresh():
    agora = crew.time.time()
    anterior = EM_CURSO.get("processo")
    if anterior is not None and anterior.poll() is None:
        return None
    if agora - EM_CURSO.get("t", agora - INTERVALO) < INTERVALO:
        return None
    try:
        EM_CURSO.update(processo=disparar(), t=agora)
    except OSError as e:
        EM_CURSO.update(processo=None, t=agora)
        return "não consegui abrir a limpeza (gc): %s" % e
    return None


def registrar(sub):
    s = sub.add_parser("gc", help="kill old leftovers: test browsers (Chrome for Testing, Playwright's Chromium, chrome-headless-shell) older than --horas whose machine lock nobody holds since before them, on this machine and, from the VPS, on the Mac; and the pane and folder of workers already closed. Never touches anything that looks like Anki or CloakBrowser nor whatever listens on port 8766. The watcher runs it once an hour")
    s.add_argument("--horas", type=float, default=HORAS, help="age, in hours, from which a test process counts as a leftover (default: %d)" % HORAS)
    s.add_argument("--maquina", choices=("vps", "mac"), help="kill test processes only on this machine (the panes and folders of closed workers are still cleaned)")
    s.add_argument("--ver", action="store_true", help="only show what would be killed, closed and deleted")
    s.set_defaults(fn=comando)
