import concurrent.futures
import contextlib
import datetime
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import time

import base

LANCADOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fila_dos_pods.py")
MEMORIA_CHEIA, NUCLEOS_CHEIOS, SUMIU_SEGUNDOS = 25.6e9, 0.8, 600
REPETICOES, POR_RODADA, ULTIMA_ANTES_DO_FIM = 2, 10, 15 * 60
PRESSAO_CHEIA, VAGAS_DE_INICIO, MAIS_VAGAS, SUBIDA_SEGUNDOS, COTA_NO_FIM = 90, 12, 2, 180, 85
NOME_DE_TAREFA = re.compile(r"[a-z0-9][a-z0-9-]{1,24}")
AVISO_DO_POD = """
Você roda num pod alugado, que é apagado com hora marcada. Regras daqui, acima do resto do brief:
- Só código público. Não procure nem peça chave, token ou dado do dono.
- Não há login do GitHub: nada de push, PR nem `gh`. Faça commits locais e pequenos na sua branch; a VPS os busca sozinha e abre a PR quando você escrever o relatório e parar.
- Commit a cada passo que funciona: o que não estiver em commit pode se perder.
- Nada de chamada paga a API de IA. Use os serviços de mentira dos testes.
- A máquina tem 16 núcleos e 32 GB, divididos com até 19 outros agentes. `free` e `uptime` mostram o servidor inteiro, não o pod: leia `/sys/fs/cgroup/memory.stat` (linha `anon`) e `/sys/fs/cgroup/cpu.pressure`. Suíte inteira, e2e e mutação só com `python3 ~/home-repo/scripts/crew.py pesado -- <comando>`: juntas elas dividem 8 núcleos. Fora disso, rode só o teste do arquivo em que mexe, com no máximo 2 processos.
- Outros agentes dividem este /tmp. Todo script, cópia e saída seus ficam em `$TMPDIR`, que é só seu; nunca `/tmp/mut.py` e parecidos. Processo só se para pelo PID que você abriu: nada de pkill, killall ou apagar o que você não criou.
- Esperando um comando de segundo plano, acompanhe a saída dele em vez de dormir às cegas.
- Escreva o relatório ao terminar, mesmo que não tenha achado nada: é ele que avisa a VPS.
"""
PARTIR_DE = """
Antes de tudo, ponha a sua branch em cima da branch `{0}`: `git fetch origin {0} && git reset --hard FETCH_HEAD`. Não mexa nela. A sua PR será empilhada nela.
"""


def ler_tarefas(arquivo):
    with open(arquivo, encoding="utf-8") as f:
        tarefas = json.load(f)
    for t in tarefas:
        if t["repo"] not in base.REPOS or not NOME_DE_TAREFA.fullmatch(t["tarefa"]):
            raise SystemExit("recusado: repo ou nome fora da regra em %r" % t.get("tarefa"))
        if not t.get("avanca", "pi/").startswith("pi/"):
            raise SystemExit("recusado: %s só pode avançar uma branch pi/" % t["tarefa"])
        faltam = [campo for campo in ("tipo", "triagem", "pedido", "pronto") if not t.get(campo)]
        if faltam:
            raise SystemExit("recusado: %s sem %s" % (t["tarefa"], ", ".join(faltam)))
    if len({t["tarefa"] for t in tarefas}) != len(tarefas):
        raise SystemExit("recusado: nome de tarefa repetido")
    return [dict(t, estado="espera") for t in tarefas]


def crew(*args, prazo=240):
    lancador = [LANCADOR] if args[0] == "spawn" else []
    feito = subprocess.run([sys.executable, *lancador, base.CREW, *args], capture_output=True, text=True, timeout=prazo, check=False)
    try:
        return json.loads(feito.stdout)
    except ValueError:
        return dict(ok=False, error=(feito.stderr or feito.stdout)[-300:])


def branch_ja_existe(tarefa):
    feito = subprocess.run(["git", "ls-remote", "--heads", "https://github.com/vinicius928e8r84/" + tarefa["repo"], "refs/heads/pi/" + tarefa["tarefa"]],
                           capture_output=True, text=True, timeout=60, check=False)
    return feito.returncode != 0 or bool(feito.stdout.strip())


def abrir(tarefa, nome, cota_liberada):
    nome_no_crew = tarefa["tarefa"] + ("-r%d" % tarefa["repetida"] if tarefa.get("repetida") else "")
    if branch_ja_existe(dict(tarefa, tarefa=nome_no_crew)):
        return dict(estado="recusada", motivo="a branch já existe no GitHub, ou ele não respondeu")
    pedido = base.caminho("pedido-%s.md" % tarefa["tarefa"])
    with open(pedido, "w", encoding="utf-8") as f:
        f.write(tarefa["pedido"].strip() + "\n" + (PARTIR_DE.format(tarefa["base"]) if tarefa.get("base") else "") + AVISO_DO_POD)
    args = ["spawn", tarefa["repo"], nome_no_crew, "--host", nome, "--type", tarefa["tipo"], "--triagem", tarefa["triagem"],
            "--request-file", pedido, "--done", tarefa["pronto"]] + (["--model", tarefa["modelo"]] if tarefa.get("modelo") else []) + (["--revisa", tarefa["revisa"]] if tarefa.get("revisa") else [])
    ensaio = crew(*args, "--dry-run")
    espera = ensaio.get("espera") or ""
    libera = cota_liberada and espera.startswith("cota perto")
    if ensaio.get("queued") and not libera:
        return dict(estado="espera", motivo=espera)
    feito = crew(*args)
    if feito.get("queued") and libera:
        crew("fila", "--liberar", feito["name"])
    if not feito.get("ok"):
        return dict(estado="falhou", motivo=str(feito.get("error"))[:300], pod=nome)
    return dict(estado="aberta", motivo="", pod=nome, worker=feito["name"], desde=time.time())


def anotar_tarefa(nome_da_tarefa, novo):
    with base.mudar() as estado:
        next(t for t in estado["tarefas"] if t["tarefa"] == nome_da_tarefa).update(novo)
    if novo["estado"] != "espera":
        base.anotar("tarefa %s: %s %s" % (nome_da_tarefa, novo["estado"], novo.get("motivo", "")))


def do_pod(nome):
    pasta = os.environ.get("CREW_STATE_DIR") or os.path.join(os.path.dirname(os.path.dirname(base.CREW)), "state", "crew")
    nasceu, achados = base.ler()["pods"][nome]["criado"], []
    for ficha in sorted(glob.glob(os.path.join(pasta, "*", "meta.json"))):
        with contextlib.suppress(OSError, ValueError):
            with open(ficha, encoding="utf-8") as f:
                texto = f.read()
            meta = json.loads(texto) if '"%s"' % nome in texto else {}
            if meta.get("host") == nome and not meta.get("closed") and datetime.datetime.fromisoformat(meta["started"]).timestamp() >= nasceu - 1:
                achados.append(meta)
    return achados


def parados(nome, metas):
    if not metas:
        return set()
    feito = base.no_pod(nome, "cd crew-state && for n in %s; do test -s $n/report.md && grep -q '\"idle\"' $n/state.json && echo $n; done; true"
                   % " ".join(shlex.quote(m["name"]) for m in metas), 30)
    if feito.returncode:
        raise RuntimeError("não li os workers")
    return set(feito.stdout.split())


def na_fila_do_crew():
    resposta = crew("fila")
    if "fila" not in resposta:
        raise RuntimeError("não li a fila do crew")
    return {t["name"] for t in resposta["fila"]}


def medir(nome):
    feito = base.no_pod(nome, "awk '$1==\"anon\"{print $2}' /sys/fs/cgroup/memory.stat; awk '$1==\"usage_usec\"{print $2}' /sys/fs/cgroup/cpu.stat; "
                        "awk '$1==\"some\"{sub(\"avg60=\",\"\",$3); print $3}' /sys/fs/cgroup/cpu.pressure", 20)
    memoria, cpu, pressao = (float(n) for n in feito.stdout.split())
    agora = time.time()
    with base.mudar() as estado:
        pod = estado["pods"][nome]
        antes = pod.get("medida")
        nucleos = (cpu - antes["cpu"]) / 1e6 / max(1, agora - antes["quando"]) if antes else 0
        pod["medida"] = dict(quando=agora, cpu=cpu, memoria=memoria, nucleos=round(nucleos, 1), pressao=pressao)
        cabe = memoria < MEMORIA_CHEIA * pod.get("nucleos", 16) / 16 and pressao < PRESSAO_CHEIA
        return cabe, cabe and nucleos < NUCLEOS_CHEIOS * pod.get("nucleos", 16)


def andar_a_fila():
    feito = subprocess.run([sys.executable, LANCADOR, base.CREW], capture_output=True, text=True, timeout=240, check=False)
    if feito.returncode:
        base.anotar("a fila do crew não andou: %s" % (feito.stdout + feito.stderr)[-300:])


def cota_fechada():
    pasta = os.environ.get("CREW_STATE_DIR") or os.path.join(os.path.dirname(os.path.dirname(base.CREW)), "state", "crew")
    try:
        with open(os.path.join(pasta, "_cota.json"), encoding="utf-8") as f:
            cota = json.load(f)
        usado = (cota["janelas"].get("7d") or {}).get("usado") or 0
    except (OSError, ValueError, KeyError, AttributeError):
        return False
    acabou = cota.get("status") == "rejected"
    aviso = "acabou" if acabou else "85" if usado >= COTA_NO_FIM else None
    if aviso and base.ler().get("cota_avisada") != aviso:
        with base.mudar() as estado:
            estado["cota_avisada"] = aviso
        base.avisar("%s: %s%% da cota da semana usados" % ("parei de abrir tarefas, o Claude recusou" if acabou else "restam 15% ou menos", usado))
    return acabou


def mortos(nome, metas):
    if not metas:
        return set()
    feito = base.no_pod(nome, "cd crew-state && for n in %s; do p=$(sed -n 's/.*\"pid\":\\([0-9]*\\).*/\\1/p' $n/state.json 2>/dev/null); "
                        "[ -n \"$p\" ] && ! kill -0 $p 2>/dev/null && echo $n; done; true" % " ".join(shlex.quote(m["name"]) for m in metas), 30)
    if feito.returncode:
        raise RuntimeError("não li os processos")
    return set(feito.stdout.split())


def relatorio_na_vps(worker):
    arquivo = base.caminho("relatorios/%s.md" % worker)
    return os.path.exists(arquivo) and os.path.getsize(arquivo) > 0


def devolver(tarefa, motivo):
    if next(t for t in base.ler()["tarefas"] if t["tarefa"] == tarefa["tarefa"])["estado"] != tarefa["estado"] and tarefa["estado"] == "aberta":
        return
    vezes = tarefa.get("repetida", 0)
    base.anotar("tarefa %s: falhou: %s" % (tarefa["tarefa"], motivo))
    novo = dict(estado="espera", repetida=vezes + 1) if vezes < REPETICOES else dict(estado="falhou")
    anotar_tarefa(tarefa["tarefa"], dict(novo, motivo=motivo))


def falha_ao_abrir(worker, desde):
    pasta = os.environ.get("CREW_STATE_DIR") or os.path.join(os.path.dirname(os.path.dirname(base.CREW)), "state", "crew")
    try:
        with open(os.path.join(pasta, "events.jsonl"), encoding="utf-8") as f:
            eventos = [json.loads(linha) for linha in f if '"%s"' % worker in linha and '"spawn' in linha and linha.endswith("}\n")]
    except (OSError, ValueError):
        return None
    eventos = [e for e in eventos if e.get("worker") == worker and datetime.datetime.fromisoformat(e["at"]).timestamp() >= int(desde) - 1]
    return str(eventos[-1].get("error"))[:200] if eventos and eventos[-1]["kind"] == "spawn_failed" else None


def acertar_as_abertas(nome, metas, prontos):
    no_pod, na_fila, caidos = {m["name"] for m in metas}, na_fila_do_crew(), mortos(nome, metas)
    esperando = 0
    for tarefa in [t for t in base.ler()["tarefas"] if t["estado"] == "aberta" and t["pod"] == nome]:
        worker = tarefa["worker"]
        if worker in na_fila:
            esperando += 1
        elif relatorio_na_vps(worker) and (worker in prontos or worker in caidos or worker not in no_pod):
            anotar_tarefa(tarefa["tarefa"], dict(estado="pronta"))
        elif worker in caidos:
            devolver(tarefa, "o agente caiu sem relatório")
        elif worker not in no_pod:
            motivo = falha_ao_abrir(worker, tarefa["desde"])
            if motivo or time.time() - tarefa["desde"] > SUMIU_SEGUNDOS:
                devolver(tarefa, "não abriu: %s" % (motivo or "sumiu sem relatório"))
    return esperando, len(no_pod - prontos - caidos)


def cercar_as_pesadas(nome, metas):
    pesadas = [m["name"] for m in metas if not tarefa_do(m["name"]).get("leve")]
    if pesadas:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cerca.py"), encoding="utf-8") as f:
            base.no_pod(nome, "python3 - " + " ".join(shlex.quote(n) for n in pesadas), 40, f.read())


def vagas_do_pod(nome, vivos, cabe):
    with base.mudar() as estado:
        pod, agora = estado["pods"][nome], time.time()
        teto = max(1, estado["agentes"] * pod.get("nucleos", 16) // 16)
        vagas = pod.setdefault("vagas", min(teto, VAGAS_DE_INICIO))
        if cabe and vivos >= vagas and vagas < teto and agora - pod.get("subiu", 0) > SUBIDA_SEGUNDOS:
            vagas = min(teto, vagas + MAIS_VAGAS)
            pod.update(vagas=vagas, subiu=agora)
            base.anotar("%s: limite sobe para %d agentes" % (nome, vagas))
        return 0 if pod.get("sem_novas") else min(vagas, teto)


def reservar(cabe_pesada):
    with base.mudar() as estado:
        proxima = next((t for t in estado["tarefas"] if t["estado"] == "espera" and (cabe_pesada or t.get("leve"))), None)
        if proxima:
            proxima["estado"] = "abrindo"
        return dict(proxima) if proxima else None


def soltar_as_reservas():
    with base.mudar() as estado:
        for tarefa in estado["tarefas"]:
            if tarefa["estado"] == "abrindo":
                tarefa["estado"] = "espera"


def abrir_a_proxima(nome, cabe_pesada):
    proxima = reservar(cabe_pesada)
    if not proxima:
        return False
    try:
        novo = abrir(proxima, nome, base.ler()["cota_liberada"])
    except Exception as e:
        novo = dict(estado="falhou", motivo=repr(e)[:200])
    if novo["estado"] == "falhou":
        devolver(proxima, "não abriu: " + novo["motivo"])
        return False
    anotar_tarefa(proxima["tarefa"], novo)
    return True


def alimentar(nome, metas, prontos):
    esperando, vivos = acertar_as_abertas(nome, metas, prontos)
    cabe, cabe_pesada = medir(nome)
    vagas = vagas_do_pod(nome, vivos, cabe)
    if not cabe or time.time() >= base.ler()["fim"] - ULTIMA_ANTES_DO_FIM or cota_fechada():
        return
    lugares = [cabe_pesada and lugar < VAGAS_DE_INICIO for lugar in range(vivos + esperando, min(vagas, vivos + POR_RODADA))]
    with concurrent.futures.ThreadPoolExecutor(POR_RODADA) as juntas:
        abriu = list(juntas.map(lambda pesada: abrir_a_proxima(nome, pesada), lugares))
    if esperando or any(abriu):
        andar_a_fila()


def clone_na_vps(repo):
    with open(os.environ.get("CREW_REPOS") or os.path.join(os.path.dirname(os.path.dirname(base.CREW)), "repos.json"), encoding="utf-8") as f:
        return os.path.expanduser(json.load(f)[repo]["path"])


def coletar(nome):
    certo = True
    for repo in base.REPOS:
        ambiente = dict(os.environ, GIT_SSH_COMMAND="ssh -F %s -o BatchMode=yes" % shlex.quote(base.caminho("ssh.config")), GIT_TERMINAL_PROMPT="0")
        feito = subprocess.run(["git", "-C", clone_na_vps(repo), "-c", "fetch.fsckObjects=true", "fetch", "--quiet", "--no-tags", "--no-write-fetch-head",
                                "%s:%s" % (nome, repo), "+refs/heads/pi/*:refs/pods/%s/*" % nome], env=ambiente, capture_output=True, text=True, timeout=120, check=False)
        if feito.returncode:
            certo = False
            base.anotar("%s: não busquei %s: %s" % (nome, repo, feito.stderr[-200:]))
    os.makedirs(base.caminho("relatorios"), exist_ok=True)
    guardadas = {t.get("worker") for t in base.ler()["tarefas"] if t["estado"] == "pronta"}
    for meta in do_pod(nome):
        if meta["name"] in guardadas and relatorio_na_vps(meta["name"]):
            continue
        lido = base.no_pod(nome, "cat crew-state/%s/report.md" % shlex.quote(meta["name"]), 25)
        if lido.returncode == 0:
            with open(base.caminho("relatorios/%s.md" % meta["name"]), "w", encoding="utf-8") as f:
                f.write(lido.stdout)
    return certo


def git(repo, *args, prazo=120):
    return subprocess.run(["git", "-C", clone_na_vps(repo), *args], capture_output=True, text=True, errors="replace", timeout=prazo, check=False)


def tarefa_do(worker):
    return next((t for t in base.ler()["tarefas"] if t.get("worker") == worker), {})


def fica_na_vps(worker):
    tarefa = re.sub(r"^(pm|home)-|-r\d+$", "", worker)
    achadas = [t for t in base.ler()["tarefas"] if worker == t.get("worker") or tarefa == t["tarefa"]]
    return not achadas or any(t.get("publicar") is False for t in achadas)


def motivo_para_segurar(repo, intervalo):
    mudou = git(repo, "log", "-p", "--no-ext-diff", "--no-textconv", "--text", "--format=%B", intervalo)
    arquivos = git(repo, "log", "--name-only", "--format=", intervalo)
    if mudou.returncode or arquivos.returncode:
        return "não consegui ler os commits"
    if base.segredo() in mudou.stdout or base.FORMA_DO_SEGREDO.search(mudou.stdout):
        return "há um segredo nos commits"
    if any(a.startswith((".github/", '".github/')) for a in arquivos.stdout.splitlines()):
        return "mexe em .github, que roda com os segredos do GitHub"
    return None


def publicar(nome, meta):
    repo, branch = meta["repo"], meta["branch"]
    ref = "refs/pods/%s/%s" % (nome, branch.removeprefix("pi/"))
    ponta = git(repo, "rev-parse", "--verify", "--quiet", ref).stdout.strip()
    feitas = base.ler().get("publicadas", {})
    if repo not in base.REPOS or not ponta or feitas.get(meta["name"]) == ponta:
        return
    de_onde = tarefa_do(meta["name"]).get("base", "main")
    git(repo, "fetch", "--quiet", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (de_onde, de_onde))
    intervalo = "origin/%s..%s" % (de_onde, ponta)
    assuntos = git(repo, "log", "--reverse", "--format=%s", intervalo).stdout.splitlines()
    if not assuntos:
        return
    motivo = "a tarefa pede para não publicar" if fica_na_vps(meta["name"]) else motivo_para_segurar(repo, intervalo)
    if not motivo:
        motivo = "é um ensaio" if os.environ.get("PODS_API_FALSA") else enviar(repo, (tarefa_do(meta["name"]).get("avanca") or branch, de_onde), ponta, assuntos[0])
    with base.mudar() as estado:
        estado.setdefault("publicadas", {})[meta["name"]] = ponta
    base.avisar("%s: %s" % (meta["name"], "NÃO enviei: %s. Está em %s" % (motivo, ref) if motivo else "branch %s enviada, PR em rascunho" % branch))


def enviar(repo, ramos, ponta, titulo):
    branch, de_onde = ramos
    enviado = git(repo, "push", "origin", "%s:refs/heads/%s" % (ponta, branch), prazo=300)
    if enviado.returncode:
        return "o push falhou: %s" % enviado.stderr[-200:]
    dono = ["-R", "vinicius928e8r84/" + repo]
    aberta = subprocess.run(["gh", "pr", "list", *dono, "--head", branch, "--json", "number"], capture_output=True, text=True, timeout=60, check=False)
    if aberta.returncode == 0 and json.loads(aberta.stdout):
        return None
    feita = subprocess.run(["gh", "pr", "create", *dono, "--draft", "--head", branch, "--base", de_onde, "--title", titulo, "--body",
                            "Feito num pod alugado e enviado pela VPS. Falta conferir: os testes daqui e a revisão."], capture_output=True, text=True, timeout=60, check=False)
    return None if feita.returncode == 0 else "a branch subiu, mas a PR não abriu: %s" % feita.stderr[-200:]


def publicar_todos(nome, metas):
    for meta in metas:
        publicar(nome, meta)
    return True


SALVAR = ("cd worktrees 2>/dev/null || exit 0; for p in */; do git -C \"$p\" add -A; git -C \"$p\" diff --cached --quiet || "
          "git -C \"$p\" commit -q --no-verify -m 'WIP: o pod fechou antes do fim'; done")


def fechar_workers(nome):
    for meta in do_pod(nome):
        fechado = crew("close", meta["name"], "--force", prazo=90)
        if not fechado.get("ok"):
            base.anotar("%s: o crew não fechou %s: %s" % (nome, meta["name"], fechado.get("error")))
    return True


def despedir(nome):
    metas = do_pod(nome)
    passos = (("salvar o que faltava", lambda: base.deu_certo(nome, SALVAR, 60)), ("buscar os commits", lambda: coletar(nome)),
              ("enviar as branches", lambda: publicar_todos(nome, metas)), ("fechar os workers", lambda: fechar_workers(nome)))
    falhou = []
    for passo, fazer in passos:
        try:
            certo = fazer()
        except Exception as e:
            certo = False
            base.anotar("%s: %s: %r" % (nome, passo, e))
        if not certo:
            falhou.append(passo)
            base.avisar("%s: não consegui %s" % (nome, passo))
    return not set(falhou) & {"salvar o que faltava", "buscar os commits"}
