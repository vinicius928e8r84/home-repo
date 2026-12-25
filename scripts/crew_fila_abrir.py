import contextlib
import datetime
import os
import shlex
import types

Fail = None
crew = None

DO_AMBIENTE = ("herdr", "fetch", "ssh")
SEM_PAINEL = "este processo não tem painel do Herdr: a Tarefa local espera o Vigia"


def fila():
    return crew.module("crew_fila")


@contextlib.contextmanager
def vez():
    os.makedirs(crew.STATE, exist_ok=True)
    with open(os.path.join(crew.STATE, "_fila-rodada.lock"), "a+b") as trava:
        yield fila().tentar_travar(trava)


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


def sem_trabalho(host, pasta, branch, base):
    if rodar(host, "git", "-C", pasta, "rev-parse", "--abbrev-ref", "HEAD").strip() != branch:
        return False
    sujeira = rodar(host, "git", "-C", pasta, "status", "--porcelain", "--ignored").strip()
    return not sujeira and rodar(host, "git", "-C", pasta, "rev-list", "--count", base + "..HEAD").strip() == "0"


def existe(host, pasta):
    return crew.module("crew_remote").path_exists(host, pasta, "-d") if host else os.path.isdir(pasta)


def limpar_a_sobra(tarefa, host):
    pedido, host = tarefa["pedido"], maquina_remota(host)
    repo = crew.load("repos.json")[pedido["repo"]]
    casa = rodar(host, "printenv", "HOME").strip() if host else os.path.expanduser("~")
    clone = crew.module("crew_remote").absolute(repo["path"], casa)
    pasta = "%s/worktrees/%s-%s" % (casa, pedido["repo"], pedido["task"])
    branch = repo.get("branch", "{task}").format(task=pedido["task"], date=datetime.date.today().strftime("%Y%m%d"))
    if existe(host, pasta):
        if not sem_trabalho(host, pasta, branch, "origin/" + repo.get("default_branch", "main")):
            return
        rodar(host, "git", "-C", clone, "worktree", "remove", pasta)
    rodar(host, "git", "-C", clone, "branch", "-d", branch)


def tentar(tarefa, host):
    if tarefa.get("abrindo") or tarefa.get("sobra"):
        try:
            limpar_a_sobra(tarefa, host)
        except Fail as e:
            if e.step in DO_AMBIENTE:
                raise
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
    if not mudar(tarefa["name"], abrindo=True):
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
