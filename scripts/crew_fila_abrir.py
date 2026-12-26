import contextlib
import datetime
import os
import re
import shlex
import time
import types

Fail = None
crew = None

ESPERA_DA_VEZ_SEGUNDOS = 30
DO_AMBIENTE = ("herdr", "fetch", "ssh", "abrindo")
SEM_PAINEL = "este processo não tem painel do Herdr: a Tarefa local espera o Vigia"
PASTAS_DOS_PROCESSOS = """cd "$1" && pwd -P && cd / || exit 1
if [ -d /proc/self ]; then for p in /proc/[0-9]*/cwd; do readlink "$p"; done 2>/dev/null
elif command -v lsof >/dev/null; then lsof -a -d cwd -Fn | sed -n 's/^n//p'; fi
true"""


def fila():
    return crew.module("crew_fila")


@contextlib.contextmanager
def vez():
    os.makedirs(crew.STATE, exist_ok=True)
    with open(os.path.join(crew.STATE, "_fila-rodada.lock"), "a+b") as trava:
        yield fila().tentar_travar(trava)


def nome_preso(nome):
    return fila().trancar(os.path.join(crew.STATE, "_abrindo", nome), "abrindo", "%s está sendo aberto" % nome)


def mudar(nome, **campos):
    with fila().trava():
        tarefas = fila().ler()
        achada = next((tarefa for tarefa in tarefas if tarefa["name"] == nome), None)
        if achada:
            achada.update(campos)
            fila().gravar(tarefas)
    return bool(achada)


def tirar(nome):
    with fila().trava():
        fila().gravar([tarefa for tarefa in fila().ler() if tarefa["name"] != nome])


def desde_a_entrada(meta, tarefa):
    if not meta.get("started"):
        return False
    return datetime.datetime.fromisoformat(meta["started"]) >= datetime.datetime.fromisoformat(tarefa["desde"])


def ja_aberta(tarefa):
    meta = crew.file_state(crew.meta_path(tarefa["name"]))
    return bool(meta) and (not meta.get("closed") or desde_a_entrada(meta, tarefa))


def descartar_a_que_nao_lancou(tarefa):
    caminho = crew.meta_path(tarefa["name"])
    meta = crew.file_state(caminho)
    if meta and not (meta.get("closed") or meta.get("pane") or meta.get("error")):
        os.remove(caminho)


def por_abrir(tarefas):
    restam = []
    for tarefa in tarefas:
        if tarefa.get("abrindo"):
            descartar_a_que_nao_lancou(tarefa)
        if ja_aberta(tarefa):
            tirar(tarefa["name"])
        else:
            restam.append(tarefa)
    return restam


def maquina_remota(host):
    host = crew.module("crew_frota").local_se_aqui(host)
    return None if host == "local" else host


def impedimento(host):
    if maquina_remota(host) or crew.module("crew_empurrar").destino() or os.environ.get("HERDR_PANE_ID"):
        return None
    return SEM_PAINEL


def rodar(host, *comando):
    if host:
        return crew.module("crew_remote").ssh(host, shlex.join(comando), "sobra")
    return crew.run("sobra", list(comando))


def criada_antes(host, pasta, desde):
    marcas = re.findall(r"@\{(\d+)\}", rodar(host, "git", "-C", pasta, "log", "-g", "--date=unix", "--format=%gd", "HEAD"))
    return not marcas or int(marcas[-1]) < int(datetime.datetime.fromisoformat(desde).timestamp())


def ramo_sem_trabalho(host, pasta, padrao, base):
    ramo = rodar(host, "git", "-C", pasta, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if not re.fullmatch(padrao, ramo):
        return None
    atalho = "!! " + crew.module("freios/dependencias").IGNORAR.lstrip("/")
    sujeira = [linha for linha in rodar(host, "git", "-C", pasta, "status", "--porcelain", "--ignored").splitlines() if linha != atalho]
    if sujeira or rodar(host, "git", "-C", pasta, "rev-list", "--count", base + "..HEAD").strip() != "0":
        return None
    return ramo


def existe(host, pasta):
    return crew.module("crew_remote").path_exists(host, pasta, "-d") if host else os.path.isdir(pasta)


def onde_fica(tarefa, host):
    pedido = tarefa["pedido"]
    repo, nome, _ = crew.worker_name(types.SimpleNamespace(**pedido))
    casa = rodar(host, "printenv", "HOME").strip() if host else os.path.expanduser("~")
    return types.SimpleNamespace(repo=repo, nome=nome, clone=crew.module("crew_remote").absolute(repo["path"], casa),
                                 pasta="%s/worktrees/%s-%s" % (casa, pedido["repo"], nome))


def limpar_a_sobra(tarefa, host):
    host = maquina_remota(host)
    lugar = onde_fica(tarefa, host)
    repo, nome, clone, pasta = lugar.repo, lugar.nome, lugar.clone, lugar.pasta
    molde = repo.get("branch", "{task}")
    ramo = molde.format(task=nome, date=datetime.date.today().strftime("%Y%m%d"))
    if existe(host, pasta):
        ramo = ramo_sem_trabalho(host, pasta, molde.format(task=nome, date=r"\d{8}"), "origin/" + repo.get("default_branch", "main"))
        if not ramo or criada_antes(host, pasta, tarefa["desde"]):
            return pasta
        rodar(host, "git", "-C", clone, "worktree", "remove", pasta)
    if rodar(host, "git", "-C", clone, "branch", "--list", ramo).strip():
        rodar(host, "git", "-C", clone, "branch", "-d", ramo)
    return None


def limpar_antes(tarefa, host):
    try:
        with nome_preso(tarefa["name"]):
            return None if ja_aberta(tarefa) else limpar_a_sobra(tarefa, host)
    except Fail as e:
        if e.step in DO_AMBIENTE:
            raise
    return None


def tentar(tarefa, host):
    if tarefa.get("abrindo") or tarefa.get("sobra"):
        limpar_antes(tarefa, host)
    crew.cmd_spawn(types.SimpleNamespace(**dict(tarefa["pedido"], host=host, dry_run=False, request_file=None, da_fila=True)))


def devolver(tarefa, passo, erro):
    falhou = None if passo in DO_AMBIENTE else passo
    if falhou and tarefa.get("falhou") != falhou:
        crew.emit("spawn_failed", tarefa["name"], step=passo, error="%s (a Tarefa voltou para a Fila)" % erro)
    campos = dict(abrindo=False, sobra=passo != "worktree", falhou=falhou)
    tarefa.update(campos)
    mudar(tarefa["name"], **campos)
    return "não abriu (%s): %s" % (passo, erro)


def abrir(tarefa, host):
    if not mudar(tarefa["name"], abrindo=True, onde=host):
        return None
    try:
        tentar(tarefa, host)
    except Exception as e:
        passo, erro = getattr(e, "step", "fila"), getattr(e, "error", repr(e))
        descartar_a_que_nao_lancou(tarefa)
        if not ja_aberta(tarefa):
            return devolver(tarefa, passo, erro)
        if not crew.file_state(crew.meta_path(tarefa["name"])).get("error"):
            crew.emit("spawn_failed", tarefa["name"], step=passo, error=erro)
    tarefa["falhou"] = None
    tirar(tarefa["name"])
    return None


@contextlib.contextmanager
def esperar_a_vez():
    limite = time.monotonic() + ESPERA_DA_VEZ_SEGUNDOS
    while True:
        with vez() as livre:
            if livre:
                yield
                return
        if time.monotonic() >= limite:
            raise Fail("fila", "a Fila está abrindo Tarefas agora; tente de novo daqui a pouco")
        time.sleep(0.2)


def quem_usa(tarefa, host, pasta):
    caminho = crew.meta_path(tarefa["name"])
    meta = crew.file_state(caminho)
    if os.path.exists(caminho) and not meta:
        return "o meta.json do worker não abre"
    if meta.get("pane") and crew.pane_alive(meta["pane"]):
        return "o painel %s ainda está aberto" % meta["pane"]
    real, *processos = rodar(host, "sh", "-c", PASTAS_DOS_PROCESSOS, "sh", pasta).splitlines()
    if not processos:
        return "não consegui listar os processos da máquina"
    return "há processo rodando nela" if any((onde + "/").startswith(real + "/") for onde in processos) else None


def o_que_sobrou(tarefa):
    if not (tarefa.get("abrindo") or tarefa.get("sobra")):
        return None
    host = tarefa.get("onde") or tarefa["pedido"].get("host")
    try:
        pasta = onde_fica(tarefa, maquina_remota(host)).pasta
        usada = existe(maquina_remota(host), pasta) and quem_usa(tarefa, maquina_remota(host), pasta)
        return "%s (%s)" % (pasta, usada) if usada else limpar_a_sobra(tarefa, host)
    except Fail as e:
        return None if e.step == "repo" else "não consegui conferir se ficou pasta: %s" % e.error


def soltar_a_pr(tarefa):
    revisao = crew.module("crew_uma_revisao")
    chaves = tarefa.get("reservas") or [alvo.chave for alvo in revisao.do_campo(types.SimpleNamespace(**tarefa["pedido"]))]
    revisao.liberar(types.SimpleNamespace(reserva_de_revisao=chaves), tarefa["name"])


def desistir(nome, motivo):
    if not (motivo or "").strip():
        raise Fail("fila", "diga por que a Tarefa sai: --tirar %s --motivo \"...\"" % nome)
    with esperar_a_vez(), nome_preso(nome):
        tarefa = next((tarefa for tarefa in fila().ler_com_trava() if tarefa["name"] == nome), None)
        if not tarefa:
            raise Fail("fila", "nenhuma Tarefa %r na Fila (veja `fila`)" % nome)
        if not por_abrir([tarefa]):
            raise Fail("fila", "%s já abriu e saiu da Fila; para parar o worker use `close %s`" % (nome, nome))
        sobrou = o_que_sobrou(tarefa)
        soltar_a_pr(tarefa)
        tirar(nome)
    crew.emit("fila_tirada", nome, motivo=motivo.strip(), **(dict(sobrou=sobrou) if sobrou else {}))
