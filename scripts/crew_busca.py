import concurrent.futures
import json
import os

Fail = None
crew = None

CONEXOES = 16
LAVISH_SEGUNDOS = 60
LAVISH_VELHO_MINUTOS = 5


def arquivo(host, assunto="estado"):
    return os.path.join(crew.STATE, "_busca", assunto, host.replace("/", "_") + ".json")


def ficha(host, assunto="estado"):
    return crew.file_state(arquivo(host, assunto))


def anotar(host, erro=None, assunto="estado", **dados):
    antes, agora = ficha(host, assunto), crew.now()
    nova = dict(antes, tentou=agora, erro=erro) if erro else dict(dados, at=agora, tentou=agora, erro=None)
    os.makedirs(os.path.dirname(arquivo(host, assunto)), exist_ok=True)
    crew.write_text(arquivo(host, assunto), json.dumps(nova, ensure_ascii=False))


def tentar(funcao, host):
    try:
        return funcao(host), None
    except ValueError as e:
        return None, "%s answered something that is not the state of its workers (%s)" % (host, e)
    except Fail as e:
        return None, "%s: %s" % (host, e.error)


def em_paralelo(funcao, hosts):
    with concurrent.futures.ThreadPoolExecutor(CONEXOES) as conexoes:
        pedidos = {conexoes.submit(tentar, funcao, host): host for host in hosts}
        for pedido in concurrent.futures.as_completed(pedidos):
            yield pedidos[pedido], *pedido.result()


def estados(por_host):
    remoto = crew.module("crew_remote")
    for host, puxado, erro in em_paralelo(lambda host: remoto.pull(host, por_host[host]), por_host):
        anotar(host, erro)
        yield host, puxado, erro


def lavish(agora=False):
    dono = crew.module("crew_dono")
    hosts = [h for h in dono.hosts() if agora or crew.minutes_since(ficha(h, "lavish").get("tentou")) * 60 >= LAVISH_SEGUNDOS or not ficha(h, "lavish")]
    for host, texto, erro in em_paralelo(dono.ler_de, hosts):
        anotar(host, erro, "lavish", texto=texto)


def lavish_salvo(host):
    salvo = ficha(host, "lavish")
    if salvo.get("erro"):
        return salvo.get("texto") or "{}", salvo["erro"]
    if not salvo:
        return "{}", "o Vigia ainda não as leu"
    velho = crew.minutes_since(salvo["at"]) >= LAVISH_VELHO_MINUTOS
    return salvo["texto"], "a última leitura do Vigia foi %s" % crew.ago(salvo["at"]) if velho else None


def snapshot(meta):
    visto = crew.file_state(os.path.join(crew.STATE, meta["name"], "watch.json"))
    turno = crew.file_state(meta["state_file"])
    estado = "gone" if visto.get("state") == "gone" else turno.get("state", "starting")
    return dict(crew.BASELINE, **dict(visto, state=estado, turns=turno.get("turns", 0), report=os.path.exists(meta["report"])))


def snapshots(metas, parado_ha):
    daqui = [m for m in metas if not m.get("host")]
    vistos = dict(zip([m["name"] for m in daqui], crew.snapshots(daqui, False, parado_ha, crew.UNSTARTED_MINUTES)))
    return [vistos[m["name"]] if m["name"] in vistos else snapshot(m) for m in metas]


def maquinas():
    hosts = sorted({m["host"] for m in crew.workers() if m.get("host")})
    fichas = [(host, ficha(host)) for host in hosts]
    return [dict(host=host, at=lida.get("at"), idade_s=round(crew.minutes_since(lida["at"]) * 60) if lida.get("at") else None, erro=lida.get("erro"))
            for host, lida in fichas]


def idade(maquina):
    if maquina["at"] is None:
        return "%s sem resposta, nunca lida" % maquina["host"] if maquina["erro"] else "%s ainda não lida pelo Vigia" % maquina["host"]
    ha = "há %d s" % maquina["idade_s"] if maquina["idade_s"] < 60 else crew.ago(maquina["at"])
    return "%s sem resposta, dado de %s" % (maquina["host"], ha) if maquina["erro"] else "%s lida %s" % (maquina["host"], ha)


def linhas():
    lidas = maquinas()
    return ["Dados das máquinas alugadas: %s" % "; ".join(idade(m) for m in lidas), ""] if lidas else []
