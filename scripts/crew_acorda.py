import json
import os
import re

Fail = None
crew = None

OCIOSO_MINUTOS = 20
SEM_PERGUNTA = re.compile(r"^\W*(nenhum|nada|n/a|-)", re.I)
SECAO = re.compile(r"^#+\s*(decisão que preciso|opções|perguntas?)\b[^\n]*\n(.*?)(?=^#+\s|\Z)", re.I | re.M | re.S)


def arquivo():
    return os.path.join(crew.STATE, "acorda.json")


def pergunta_no_relatorio(texto):
    if re.search(r"preciso da sua escolha", texto, re.I):
        return True
    for secao in SECAO.finditer(texto):
        corpo = secao.group(2).strip()
        if corpo and not SEM_PERGUNTA.match(corpo) and ("?" in corpo or not secao.group(1).lower().startswith("pergunta")):
            return True
    return False


def perguntas_no_relatorio():
    com_ask = {d["worker"] for d in crew.decisions().values() if d.get("status") == "open"}
    return {"pergunta no relatório: %s" % m["name"] for m in crew.workers()
            if m["name"] not in com_ask and pergunta_no_relatorio(crew.file_text(m["report"]))}


def prs_prontas(eventos, ciclo):
    vigia = crew.module("crew_vigia")
    ultimas = {(e.get("repo"), e.get("number")): e for e in eventos if e and e["kind"] in vigia.PRS_PRONTAS}
    return {"PR pronta: %s#%s" % chave for chave, e in ultimas.items() if not vigia.obsoleto(e, ciclo)}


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
    itens = perguntas_no_relatorio() | esperando_o_chief() | prs_prontas(eventos, ciclo)
    avisados = set(visto.get("avisados", [])) & itens
    novos = itens - avisados
    urgente = any(i.startswith("pergunta") for i in novos)
    if novos and (urgente or parado >= OCIOSO_MINUTOS * 60):
        if crew.module("crew_vigia").avisar(chief, ["trabalho esperando o chief há %d min sem turno: %s" % (parado // 60, "; ".join(sorted(itens)))]):
            avisados = itens
    crew.write_text(arquivo(), json.dumps(dict(visto, avisados=sorted(avisados))))
