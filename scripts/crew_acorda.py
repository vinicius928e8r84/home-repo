import json
import os
import re

Fail = None
crew = None

OCIOSO_MINUTOS = 20
SEM_PERGUNTA = re.compile(r"^\W*(nenhum|nada|n/a)", re.I)
SECAO = re.compile(r"^#+\s*(decisão que preciso|opções|perguntas?)[ \t]*\n(.*?)(?=^#+\s|\Z)", re.I | re.M | re.S)


def arquivo():
    return os.path.join(crew.STATE, "acorda.json")


def pergunta_no_relatorio(texto):
    if re.search(r"preciso da sua escolha", texto, re.I):
        return True
    for secao in SECAO.finditer(texto):
        corpo = secao.group(2).strip()
        if "?" in corpo and not SEM_PERGUNTA.match(corpo):
            return True
    return False


def perguntas_no_relatorio():
    com_ask = {d["worker"] for d in crew.decisions().values() if d.get("status") == "open"}
    return {"pergunta no relatório: %s" % m["name"] for m in crew.workers()
            if m["name"] not in com_ask and pergunta_no_relatorio(crew.file_text(m["report"]))}


def prs_prontas(eventos, ciclo):
    return set(eventos_prontos(eventos, ciclo))


def eventos_prontos(eventos, ciclo):
    vigia = crew.module("crew_vigia")
    abertos = {m["name"] for m in crew.workers()}
    ultimas = {(e.get("repo"), e.get("number")): e for e in eventos if e and e["kind"] in vigia.PRS_PRONTAS and e["worker"] in abertos}
    return {"PR pronta: %s#%s" % chave: e for chave, e in ultimas.items() if not vigia.obsoleto(e, ciclo)}


def esperando_o_chief():
    em_espera = set()
    for m in crew.workers():
        visto = crew.file_state(m["state_file"])
        if visto.get("state") == "idle" and os.path.exists(m["report"]):
            em_espera.add("worker em espera: %s" % m["name"])
    asks = {"ask aberto: %s" % d["id"] for d in crew.decisions().values() if d.get("status") == "open" and d["id"].startswith("P")}
    return em_espera | asks


def parado_ha(visto, turnos):
    agora = crew.time.time()
    if visto.get("turnos") != turnos or "desde" not in visto:
        visto.update(turnos=turnos, desde=agora)
    return agora - visto["desde"]


def rodada(chief, eventos, ciclo):
    visto = crew.file_state(arquivo())
    parado = parado_ha(visto, crew.module("crew_chief").visto().get("turns"))
    prontas = eventos_prontos(eventos, ciclo)
    itens = perguntas_no_relatorio() | esperando_o_chief() | prontas.keys()
    avisados = set(visto.get("avisados", [])) & itens
    novos = itens - avisados
    dizer = novos if parado >= OCIOSO_MINUTOS * 60 else {i for i in novos if i.startswith("pergunta")}
    vigia = crew.module("crew_vigia")
    linhas = []
    for item in sorted(dizer):
        nome = item.split(": ", 1)[1]
        e = prontas.get(item) or dict(kind="lembrete", worker=nome, item=item)
        if item.startswith("ask"):
            e = dict(kind="question_for_chief", id=nome, worker=crew.decisions().get(nome, {}).get("worker", nome))
        texto = "trabalho esperando o chief há %d min sem turno: %s" % (parado // 60, item)
        linhas.append(dict(vigia.aviso(e, texto), lembrete=True))
    if linhas and vigia.avisar(chief, linhas):
        avisados |= dizer
    crew.write_text(arquivo(), json.dumps(dict(visto, avisados=sorted(avisados))))
