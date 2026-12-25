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

MEMORIA_CHEIA, NUCLEOS_CHEIOS, SUMIU_SEGUNDOS = 25.6e9, 0.8, 600
REPETICOES, ULTIMA_ANTES_DO_FIM = 2, 45 * 60
NOME_DE_TAREFA = re.compile(r"[a-z0-9][a-z0-9-]{1,24}")
AVISO_DO_POD = """
Você roda num pod alugado, que é apagado com hora marcada. Regras daqui, acima do resto do brief:
- Só código público. Não procure nem peça chave, token ou dado do dono.
- Não há login do GitHub: nada de push, PR nem `gh`. Faça commits locais e pequenos na sua branch; a VPS os busca sozinha e abre a PR quando você escrever o relatório e parar.
- Commit a cada passo que funciona: o que não estiver em commit pode se perder.
- Nada de chamada paga a API de IA. Use os serviços de mentira dos testes.
- A máquina tem 16 núcleos e 32 GB, divididos com até 11 outros agentes. `free` e `uptime` mostram o servidor inteiro, não o pod: leia `/sys/fs/cgroup/memory.stat` (linha `anon`) e `/sys/fs/cgroup/cpu.pressure`. Use no máximo 4 processos em paralelo.
- Escreva o relatório ao terminar, mesmo que não tenha achado nada: é ele que avisa a VPS.
"""


def ler_tarefas(arquivo):
    with open(arquivo, encoding="utf-8") as f:
        tarefas = json.load(f)
    for t in tarefas:
        if t["repo"] not in base.REPOS or not NOME_DE_TAREFA.fullmatch(t["tarefa"]):
            raise SystemExit("recusado: repo ou nome fora da regra em %r" % t.get("tarefa"))
        faltam = [campo for campo in ("tipo", "triagem", "pedido", "pronto") if not t.get(campo)]
        if faltam:
            raise SystemExit("recusado: %s sem %s" % (t["tarefa"], ", ".join(faltam)))
    if len({t["tarefa"] for t in tarefas}) != len(tarefas):
        raise SystemExit("recusado: nome de tarefa repetido")
    return [dict(t, estado="espera") for t in tarefas]


def crew(*args, prazo=240):
    feito = subprocess.run([sys.executable, base.CREW, *args], capture_output=True, text=True, timeout=prazo, check=False)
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
        f.write(tarefa["pedido"].strip() + "\n" + AVISO_DO_POD)
    args = ["spawn", tarefa["repo"], nome_no_crew, "--host", nome, "--type", tarefa["tipo"], "--triagem", tarefa["triagem"],
            "--request-file", pedido, "--done", tarefa["pronto"]] + (["--model", tarefa["modelo"]] if tarefa.get("modelo") else [])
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
                meta = json.load(f)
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
    feito = base.no_pod(nome, "awk '$1==\"anon\"{print $2}' /sys/fs/cgroup/memory.stat; awk '$1==\"usage_usec\"{print $2}' /sys/fs/cgroup/cpu.stat", 20)
    memoria, cpu = (int(n) for n in feito.stdout.split())
    agora = time.time()
    with base.mudar() as estado:
        pod = estado["pods"][nome]
        antes = pod.get("medida")
        nucleos = (cpu - antes["cpu"]) / 1e6 / max(1, agora - antes["quando"]) if antes else 0
        pod["medida"] = dict(quando=agora, cpu=cpu, memoria=memoria, nucleos=round(nucleos, 1))
        return memoria < MEMORIA_CHEIA * pod.get("nucleos", 16) / 16, nucleos < NUCLEOS_CHEIOS * pod.get("nucleos", 16)


def andar_a_fila():
    lancador = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fila_dos_pods.py")
    feito = subprocess.run([sys.executable, lancador, base.CREW], capture_output=True, text=True, timeout=240, check=False)
    if feito.returncode:
        base.anotar("a fila do crew não andou: %s" % (feito.stdout + feito.stderr)[-300:])


def claude_recusou():
    pasta = os.environ.get("CREW_STATE_DIR") or os.path.join(os.path.dirname(os.path.dirname(base.CREW)), "state", "crew")
    try:
        with open(os.path.join(pasta, "_cota.json"), encoding="utf-8") as f:
            return json.load(f).get("status") == "rejected"
    except (OSError, ValueError):
        return False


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
    vezes = tarefa.get("repetida", 0)
    base.anotar("tarefa %s: falhou: %s" % (tarefa["tarefa"], motivo))
    novo = dict(estado="espera", repetida=vezes + 1) if vezes < REPETICOES else dict(estado="falhou")
    anotar_tarefa(tarefa["tarefa"], dict(novo, motivo=motivo))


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
        elif worker not in no_pod and time.time() - tarefa["desde"] > SUMIU_SEGUNDOS:
            devolver(tarefa, "o agente não abriu e não há relatório")
    return esperando, len(no_pod - prontos - caidos)


def alimentar(nome, metas, prontos):
    esperando, vivos = acertar_as_abertas(nome, metas, prontos)
    (ha_memoria, ha_nucleos), estado = medir(nome), base.ler()
    proxima = next((t for t in estado["tarefas"] if t["estado"] == "espera" and ha_memoria and (ha_nucleos or t.get("leve"))), None)
    vagas = max(1, estado["agentes"] * estado["pods"][nome].get("nucleos", 16) // 16)
    na_hora = time.time() < estado["fim"] - ULTIMA_ANTES_DO_FIM and not claude_recusou()
    if proxima and na_hora and vivos < vagas and not esperando:
        anotar_tarefa(proxima["tarefa"], abrir(proxima, nome, estado["cota_liberada"]))
        esperando = 1
    if esperando and ha_memoria and na_hora:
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
    for meta in do_pod(nome):
        lido = base.no_pod(nome, "cat crew-state/%s/report.md" % shlex.quote(meta["name"]), 25)
        if lido.returncode == 0:
            with open(base.caminho("relatorios/%s.md" % meta["name"]), "w", encoding="utf-8") as f:
                f.write(lido.stdout)
    return certo


def git(repo, *args, prazo=120):
    return subprocess.run(["git", "-C", clone_na_vps(repo), *args], capture_output=True, text=True, errors="replace", timeout=prazo, check=False)


def fica_na_vps(worker):
    return any(t.get("worker") == worker and t.get("publicar") is False for t in base.ler()["tarefas"])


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
    intervalo = "origin/main..%s" % ponta
    assuntos = git(repo, "log", "--reverse", "--format=%s", intervalo).stdout.splitlines()
    if not assuntos:
        return
    motivo = "a tarefa pede para não publicar" if fica_na_vps(meta["name"]) else motivo_para_segurar(repo, intervalo)
    if not motivo:
        motivo = "é um ensaio" if os.environ.get("PODS_API_FALSA") else enviar(repo, branch, ponta, assuntos[0])
    with base.mudar() as estado:
        estado.setdefault("publicadas", {})[meta["name"]] = ponta
    base.avisar("%s: %s" % (meta["name"], "NÃO enviei: %s. Está em %s" % (motivo, ref) if motivo else "branch %s enviada, PR em rascunho" % branch))


def enviar(repo, branch, ponta, titulo):
    enviado = git(repo, "push", "origin", "%s:refs/heads/%s" % (ponta, branch), prazo=300)
    if enviado.returncode:
        return "o push falhou: %s" % enviado.stderr[-200:]
    dono = ["-R", "vinicius928e8r84/" + repo]
    aberta = subprocess.run(["gh", "pr", "list", *dono, "--head", branch, "--json", "number"], capture_output=True, text=True, timeout=60, check=False)
    if aberta.returncode == 0 and json.loads(aberta.stdout):
        return None
    feita = subprocess.run(["gh", "pr", "create", *dono, "--draft", "--head", branch, "--base", "main", "--title", titulo, "--body",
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
