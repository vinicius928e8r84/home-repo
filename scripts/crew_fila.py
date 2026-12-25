import contextlib
import json
import os
import shlex
import time
import types

try:
    import fcntl
except ImportError:
    import msvcrt
    fcntl = None

Fail = None
crew = None

RESPIRO_MINUTOS = 3
CARGA_LIVRE = 8.0
CARGA_MAXIMA = 12.0
MEMORIA_LIVRE_PARALELA_MB = 6 * 1024
ABERTAS_EM_PARALELO = 3
ABERTAS_NA_RODADA = {}
COM_PRIORIDADE = ("merge", "review")
LEITURA_VELHA_MINUTOS = 10
ACORDA_APOS_MINUTOS = 15
OCIOSO_MINUTOS = 60
ESPERA_DA_TRAVA_SEGUNDOS = 30
CLONES_VALEM_SEGUNDOS = 60
CLONES_NA_VPS = {}


def arquivo():
    return os.path.join(crew.STATE, "_fila.json")


def tentar_travar(arquivo_da_trava):
    arquivo_da_trava.seek(0)
    try:
        if fcntl:
            fcntl.flock(arquivo_da_trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            msvcrt.locking(arquivo_da_trava.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return False
    return True


@contextlib.contextmanager
def trancar(caminho, passo, trancado):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    limite = time.monotonic() + ESPERA_DA_TRAVA_SEGUNDOS
    with open(caminho + ".lock", "a+b") as arquivo_da_trava:
        while not tentar_travar(arquivo_da_trava):
            if time.monotonic() > limite:
                raise Fail(passo, "%s há mais de %ds por outro processo; tente de novo" % (trancado, ESPERA_DA_TRAVA_SEGUNDOS))
            time.sleep(0.05)
        try:
            yield
        finally:
            arquivo_da_trava.seek(0)
            if not fcntl:
                msvcrt.locking(arquivo_da_trava.fileno(), msvcrt.LK_UNLCK, 1)


def trava():
    return trancar(arquivo(), "fila", "a Fila está trancada")


def ler():
    lida = crew.file_state(arquivo())
    return lida.get("tarefas", []) if isinstance(lida, dict) else []


def ler_com_trava():
    with trava():
        return ler()


def gravar(tarefas):
    os.makedirs(crew.STATE, exist_ok=True)
    crew.write_text(arquivo(), json.dumps(dict(tarefas=tarefas), ensure_ascii=False))


def pendentes():
    try:
        return bool(ler_com_trava())
    except Fail:
        return True


def recursos():
    return crew.module("crew_recursos")


def maquina_de(host):
    if not host or host == "local":
        return recursos().aqui()
    return {hospedeiro: maquina for maquina, hospedeiro in recursos().HOSPEDEIRO.items()}.get(host)


def nome_de(host):
    return recursos().NOMES.get(maquina_de(host), host)


def lugar_de(host):
    return maquina_de(host) or host


def recem_abertos(lugar):
    recentes = [meta["name"] for meta in crew.workers() if lugar_de(meta.get("host")) == lugar
                and meta.get("started") and crew.minutes_since(meta["started"]) < RESPIRO_MINUTOS]
    return recentes + ABERTAS_NA_RODADA.get(lugar, [])


def carga_de(leitura):
    return (leitura.get("cpu") or {}).get("carga_5m")


def vagas_sem_respiro(leitura):
    carga = carga_de(leitura)
    livre = (leitura.get("memoria") or {}).get("livre_mb")
    if carga is None or livre is None:
        return 1
    return ABERTAS_EM_PARALELO if carga < CARGA_LIVRE and livre > MEMORIA_LIVRE_PARALELA_MB else 1


def leitura_de(maquina):
    leitura = crew.file_state(recursos().arquivo(maquina))
    if not leitura.get("at") or crew.minutes_since(leitura["at"]) > LEITURA_VELHA_MINUTOS:
        return {}
    return leitura


SEM_COTA_CLAUDE = ("agy/", "openai-codex/")


def gasta_claude(a):
    try:
        modelo = crew.route_for(a.type, a.model)[0]
    except Fail:
        return True
    return not modelo.startswith(SEM_COTA_CLAUDE)


def motivo_da_cota(tipo, liberada, a):
    if not gasta_claude(a):
        return None
    cota = crew.module("crew_cota")
    leitura = cota.ler_arquivo()
    if not leitura and os.path.exists(cota.arquivo()):
        return "cota ilegível: tudo espera a leitura voltar"
    if not leitura or cota.velha(leitura):
        return None
    if leitura.get("status") == "rejected" and (leitura.get("extra") or {}).get("status") != "allowed":
        return "cota no limite: tudo espera o reset"
    if leitura.get("status") == "allowed_warning" and tipo not in COM_PRIORIDADE and not liberada:
        return "cota perto do limite: só merge e revisão abrem"
    return None


def motivo_da_maquina(host, tipo=None):
    if tipo in COM_PRIORIDADE:
        return None
    leitura = leitura_de(maquina_de(host))
    carga = carga_de(leitura)
    if carga is not None and carga > CARGA_MAXIMA:
        return "carga alta no %s: %s em 5 min (máximo %s para abrir)" % (nome_de(host), carga, CARGA_MAXIMA)
    recentes = recem_abertos(lugar_de(host))
    if len(recentes) >= vagas_sem_respiro(leitura):
        return "respiro: %s abriu no %s há menos de %d min e ainda não pesa na leitura dos recursos" % (recentes[0], nome_de(host), RESPIRO_MINUTOS)
    if leitura and not leitura.get("folga", True):
        return "sem Folga no %s: %s" % (nome_de(host), leitura.get("motivo"))
    return None


def teste_do_clone(caminho):
    pasta = '"$HOME"/%s' % shlex.quote(caminho[2:]) if caminho.startswith("~/") else shlex.quote(caminho)
    return "test -d %s/.git || echo %s" % (pasta, shlex.quote(caminho))


def ler_os_clones_na_vps(caminho):
    caminhos = sorted({repo.get("path", "") for repo in crew.load("repos.json").values()} | {caminho})
    try:
        saida, erro = crew.module("crew_remote").ssh("vps", "; ".join(map(teste_do_clone, caminhos)) + "; true", "clone"), None
    except Fail as e:
        saida, erro = "", "a VPS não respondeu: %s" % e.error
    CLONES_NA_VPS.update(t=crew.time.time(), vistos=set(caminhos), faltam=set(saida.splitlines()), erro=erro)


def sem_clone_na_vps(repo):
    caminho = repo.get("path", "")
    if crew.time.time() - CLONES_NA_VPS.get("t", 0) >= CLONES_VALEM_SEGUNDOS or caminho not in CLONES_NA_VPS["vistos"]:
        ler_os_clones_na_vps(caminho)
    if CLONES_NA_VPS["erro"]:
        return CLONES_NA_VPS["erro"]
    return "o repo não está clonado na VPS" if caminho in CLONES_NA_VPS["faltam"] else None


def escolher(a, repo, tipo, liberada=False):
    if getattr(a, "da_fila", False):
        return a.host or repo.get("host"), None
    fixa = a.host or repo.get("host")
    motivo = motivo_da_cota(tipo, liberada, a)
    if motivo:
        return fixa, motivo
    if fixa:
        return fixa, motivo_da_maquina(fixa, tipo)
    na_vps = motivo_da_maquina("vps", tipo) or sem_clone_na_vps(repo)
    if not na_vps:
        return "vps", None
    if maquina_de("local") == "vps":
        return None, "VPS: %s" % na_vps
    no_pc = motivo_da_maquina("local", tipo)
    if not no_pc:
        return "local", None
    return None, "VPS: %s; PC: %s" % (na_vps, no_pc)


def prioridade(tarefa):
    return (tarefa["tipo"] not in COM_PRIORIDADE, tarefa["t"])


def entrar(a, name, request, espera):
    resposta = dict(ok=True, queued=True, name=name, espera=espera, frente=getattr(a, "frente", None))
    if a.dry_run:
        return dict(resposta, dry_run=True)
    pedido = dict(repo=a.repo, task=a.task, type=a.type, model=a.model, request=request, done=a.done, context=a.context, host=a.host,
                  frente=getattr(a, "frente", None), revisa=getattr(a, "revisa", None), start_timeout=a.start_timeout, prompt_timeout=a.prompt_timeout)
    tipo = a.type or crew.load("model_routing.json").get("default")
    with trava():
        tarefas = ler()
        if any(tarefa["name"] == name for tarefa in tarefas):
            raise Fail("name", "worker %r já espera na Fila" % name)
        tarefas.append(dict(name=name, tipo=tipo, t=crew.time.time(), desde=crew.now(), espera=espera, pedido=pedido))
        gravar(tarefas)
    try:
        ligar_o_vigia()
    except Fail as e:
        return dict(resposta, lugar=len(tarefas), vigia_erro=e.error)
    return dict(resposta, lugar=len(tarefas))


def ligar_o_vigia():
    if crew.watcher_alive():
        return
    if crew.module("crew_empurrar").destino():
        crew.module("crew_frota").iniciar_vigia()
    elif os.environ.get("HERDR_PANE_ID"):
        crew.start_watcher(crew.my_pane("watch"))


def avisar_se_demorou(tarefa):
    minutos = int((crew.time.time() - tarefa["t"]) / 60)
    if tarefa.get("avisada") or not ("disco:" in tarefa["espera"] or minutos >= ACORDA_APOS_MINUTOS):
        return
    crew.emit("fila_espera", tarefa["name"], motivo=tarefa["espera"], minutos=minutos)
    tarefa["avisada"] = True


def abrir(tarefa, host):
    pedido = types.SimpleNamespace(**dict(tarefa["pedido"], host=host, dry_run=False, request_file=None, da_fila=True))
    try:
        crew.cmd_spawn(pedido)
    except Exception as e:
        if not crew.file_state(crew.meta_path(tarefa["name"])).get("error"):
            crew.emit("spawn_failed", tarefa["name"], step=getattr(e, "step", "fila"), error=getattr(e, "error", repr(e)))


def decidir(tarefa):
    pedido = tarefa["pedido"]
    repo = crew.load("repos.json").get(pedido["repo"])
    if repo is None:
        return None, None
    return escolher(types.SimpleNamespace(**pedido), repo, tarefa["tipo"], tarefa.get("liberada"))


def com_pr_aberta(meta, prs, erros):
    return meta.get("repo") in erros or any(pr.get("state") == "OPEN" and pr.get("branch") == meta.get("branch") for pr in prs.get(meta.get("repo"), []))


def ocioso_ha_muito(meta, com_decisao, prs, erros):
    visto = crew.file_state(meta["state_file"])
    parado = visto.get("state") == "idle" and crew.minutes_since(visto.get("at")) >= OCIOSO_MINUTOS
    return parado and os.path.exists(meta["report"]) and meta["name"] not in com_decisao and not com_pr_aberta(meta, prs, erros)


def fechar_o_mais_antigo():
    com_decisao = {d["worker"] for d in crew.decisions().values() if d.get("status") == "open"}
    lido = crew.file_state(crew.module("crew_prs").arquivo())
    prs, erros = lido.get("prs", {}), lido.get("erros", {})
    ociosos = [meta for meta in crew.workers() if ocioso_ha_muito(meta, com_decisao, prs, erros)]
    if ociosos:
        antigo = max(ociosos, key=lambda meta: crew.minutes_since(crew.file_state(meta["state_file"])["at"]))
        crew.module("crew_vigia").fechar(antigo["name"], force=True)


def anotar_a_rodada(vistas, abertas):
    por_nome = {tarefa["name"]: tarefa for tarefa in vistas}
    with trava():
        lidas = ler()
        tarefas = [tarefa for tarefa in lidas if tarefa["name"] not in abertas]
        for tarefa in tarefas:
            vista = por_nome.get(tarefa["name"], {})
            tarefa["espera"] = vista.get("espera", tarefa.get("espera"))
            tarefa["avisada"] = vista.get("avisada", tarefa.get("avisada", False))
        gravar(tarefas)
    return {tarefa["name"] for tarefa in lidas} - {tarefa["name"] for tarefa in tarefas}


def rodada():
    tarefas = sorted(ler_com_trava(), key=prioridade)
    proximas, espera_por_vaga = [], False
    ABERTAS_NA_RODADA.clear()
    try:
        for tarefa in tarefas:
            host, motivo = decidir(tarefa)
            tarefa["espera"] = motivo
            if motivo is None:
                proximas.append((tarefa, host))
                ABERTAS_NA_RODADA.setdefault(lugar_de(host), []).append(tarefa["name"])
            else:
                avisar_se_demorou(tarefa)
                espera_por_vaga = espera_por_vaga or not motivo.startswith("cota")
    finally:
        ABERTAS_NA_RODADA.clear()
    tiradas = anotar_a_rodada(tarefas, {tarefa["name"] for tarefa, _ in proximas})
    for tarefa, host in proximas:
        if tarefa["name"] in tiradas:
            abrir(tarefa, host)
    if not tiradas and espera_por_vaga:
        fechar_o_mais_antigo()


def quadro(tarefa):
    fixa = tarefa["pedido"].get("host")
    return dict(name=tarefa["name"], tipo=tarefa["tipo"], maquina=maquina_de(fixa) if fixa else None, frente=tarefa["pedido"].get("frente"),
                espera=tarefa.get("espera"), desde=tarefa["desde"], liberada=bool(tarefa.get("liberada")))


def comando(a):
    if a.liberar:
        with trava():
            tarefas = ler()
            achada = next((tarefa for tarefa in tarefas if tarefa["name"] == a.liberar), None)
            if not achada:
                raise Fail("fila", "nenhuma Tarefa %r na Fila (veja `fila`)" % a.liberar)
            achada["liberada"] = True
            gravar(tarefas)
    if a.andar:
        rodada()
    return dict(ok=True, fila=[quadro(tarefa) for tarefa in sorted(ler_com_trava(), key=prioridade)])


def registrar(sub):
    s = sub.add_parser("fila", help="the Tarefas waiting for Folga, with the reason and since when; --liberar lets one open despite the quota warning, --andar runs one round of the Fila now")
    s.add_argument("--liberar", metavar="NAME", help="open this Tarefa even with the quota near the limit (it still waits for Folga)")
    s.add_argument("--andar", action="store_true", help="run one round of the Fila now, as the watcher does")
    s.set_defaults(fn=comando)
