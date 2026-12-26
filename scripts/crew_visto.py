import hashlib
import json
import os

Fail = None
crew = None

FATO = {
    "turn_ended": lambda evento: dict(turns=evento.get("turns", 0)),
    "gone": lambda _: dict(state="gone"),
    "report_written": lambda _: dict(report=True),
    "merged": lambda _: dict(merged=True),
    "stalled": lambda _: dict(stalled=True),
    "not_pi": lambda _: dict(not_pi=True),
    "stopped": lambda evento: dict(cause=evento.get("cause")),
    "never_started": lambda _: dict(unstarted=True),
}


def tamanho():
    return os.path.getsize(crew.EVENTS) if os.path.exists(crew.EVENTS) else 0


def eventos_depois_de(posicao):
    if not os.path.exists(crew.EVENTS):
        return []
    with open(crew.EVENTS, "rb") as arquivo:
        arquivo.seek(posicao)
        inteiras = arquivo.read().rpartition(b"\n")[0]
    linhas = inteiras.decode("utf-8", "replace").split("\n")
    return [e for e in crew.jsonl_entries(crew.EVENTS, linhas)[0] if isinstance(e, dict)]


def do_worker(nome, caminho):
    marca = crew.file_state(caminho)
    posicao = marca.get("eventos") if marca else 0
    gravado = {}
    for evento in eventos_depois_de(posicao) if isinstance(posicao, int) else []:
        if evento.get("worker") != nome or evento.get("maquina"):
            continue
        if evento.get("kind") in ("spawned", "closed", "resumed"):
            gravado = {}
        elif evento.get("kind") in FATO:
            gravado.update(FATO[evento["kind"]](evento))
    return dict(crew.BASELINE, **dict(marca, **gravado))


def marcar(caminho, visto):
    crew.write_text(caminho, json.dumps(dict(visto, eventos=tamanho())))


def novos_da_maquina(ficha, eventos):
    gravados = eventos_depois_de(ficha.get("eventos", 0)) if eventos else []
    return [e for e in eventos if e not in gravados]


def emitir_da_maquina(ficha, tipo, maquina, **extra):
    recentes = eventos_depois_de(ficha["eventos"]) if "eventos" in ficha else []
    if not any(e.get("kind") == tipo and e.get("maquina") == maquina for e in recentes):
        crew.emit(tipo, maquina, maquina=maquina, **extra)


def origem(*partes):
    return hashlib.sha256(json.dumps(partes, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def ja_pedida(ask):
    if not ask.get("origem"):
        return None
    iguais = [d for d in crew.decisions().values() if d.get("origem") == ask["origem"]]
    return next((d for d in iguais if d.get("status") == "open" or not ask.get("so_aberta")), None)


def avisar_do_pedido(entrada, tipo, repetido):
    if repetido and any(e.get("kind") == tipo and e.get("id") == entrada["id"] for e in eventos_depois_de(0)):
        return
    crew.emit(tipo, entrada["worker"], id=entrada["id"], question=entrada["question"])
