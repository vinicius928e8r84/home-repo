import json
import os

Fail = None
crew = None

PERGUNTA_HORAS = 24
PARADO_HORAS = 6
PARADO = "parado "
DISCO_AVISOS_GB = (25, 15)
DISCO_REARMA_GB = 30
LEITURA_VELHA_MINUTOS = 15
FINAL = "final sem conferir "
VIDEOS = os.path.join("~", "edicao-padrao")


def arquivo():
    return os.path.join(crew.STATE, "prazos.json")


def disco_livre(maquina):
    recursos = crew.module("crew_recursos")
    lido = recursos.ler_arquivo(maquina)
    if not lido.get("alcancavel") or crew.minutes_since(lido.get("at")) > LEITURA_VELHA_MINUTOS:
        return None
    return recursos.mediana(lido.get("historico") or [], "disco_livre_gb")


def discos(avisados):
    recursos, itens = crew.module("crew_recursos"), {}
    for maquina in recursos.MAQUINAS:
        livre = disco_livre(maquina)
        chaves = {limite: "disco %s abaixo de %d" % (maquina, limite) for limite in DISCO_AVISOS_GB}
        if livre is None or livre <= DISCO_REARMA_GB:
            itens.update({item: None for item in chaves.values() if item in avisados})
        abaixo = [limite for limite in DISCO_AVISOS_GB if livre is not None and livre < limite]
        itens.update({chaves[limite]: None for limite in abaixo})
        if abaixo:
            itens[chaves[min(abaixo)]] = "disco do %s com %s GB livres: apague o que sobra antes que as tarefas novas parem" % (recursos.NOMES[maquina], recursos.decimal(livre))
    return itens


def perguntas_do_dono():
    return [d for d in crew.decisions().values() if d.get("status") == "open" and d["id"].startswith("D")]


def perguntas_velhas():
    itens = {}
    for d in perguntas_do_dono():
        horas = crew.minutes_since(d["at"]) // 60
        if horas >= PERGUNTA_HORAS:
            itens["pergunta %s de %s" % (d["id"], d["at"])] = "%s espera o dono há %d h (%s): lembre-o, ou registre com `answer` por que ela perdeu o sentido «%s»" % (
                d["id"], horas, d["worker"], " ".join(d["question"].split())[:80])
    return itens


def pr_aberta(meta):
    prs = crew.file_state(crew.module("crew_prs").arquivo()).get("prs", {}).get(meta["repo"], [])
    return next((" com a PR #%d aberta" % pr["number"] for pr in prs if pr.get("state") == "OPEN" and pr.get("branch") == meta["branch"]), "")


def parados_com_relatorio(avisados, erros):
    try:
        return achar_parados()
    except Exception as e:
        erros.append("parados: %s: %s" % (type(e).__name__, e))
        return {item: None for item in avisados if item.startswith(PARADO)}


def achar_parados():
    com_pergunta, itens = {d["worker"] for d in crew.decisions().values() if d.get("status") == "open"}, {}
    for meta in crew.workers():
        visto = crew.file_state(meta["state_file"])
        if visto.get("state") != "idle" or meta["name"] in com_pergunta or not os.path.exists(meta["report"]):
            continue
        horas = crew.minutes_since(visto.get("at")) // 60
        if horas >= PARADO_HORAS:
            itens[PARADO + meta["name"]] = "%s entregou o relatório e está parado há %d h%s: leia %s e feche com `crew.py close %s`, ou mande o próximo passo" % (
                meta["name"], horas, pr_aberta(meta), meta["report"], meta["name"])
    return itens


def recusar_fechar(meta):
    nome, onde = meta["name"], " na máquina %s" % meta["host"] if meta.get("host") else ""
    abertas = [d["id"] for d in perguntas_do_dono() if d["worker"] == nome]
    if abertas:
        raise Fail("close", "%s tem pergunta ao dono sem resposta (%s): leve-a ao dono antes de fechar; se ela perdeu o sentido, registre por que com `crew.py answer %s \"...\"`. Se o answer falhar porque o painel não recebe, feche o painel (`herdr pane close %s`%s), repita o answer e depois o close" % (
            nome, ", ".join(abertas), abertas[0], meta.get("pane"), onde))


def finais_sem_conferir(avisados, erros):
    try:
        achados, falhas = crew.module("video/revisar/sem_conferir").atrasados(os.path.expanduser(VIDEOS))
    except Exception as e:
        achados, falhas = [], ["%s: %s" % (type(e).__name__, e)]
    erros += falhas
    itens = {item: None for item in avisados if falhas and item.startswith(FINAL)}
    itens.update({"%s%s %d" % (FINAL, a["video"], a["feito"]): "%s ficou pronto há %d h e não tem resultado do conferir: rode `%s`" % (a["video"].name, a["horas"], a["comando"]) for a in achados})
    return itens


def ja_avisados():
    lido = crew.file_state(arquivo())
    lista = lido.get("avisados") if isinstance(lido, dict) else None
    return set(lista) if isinstance(lista, list) else set()


def itens(avisados, erros=None):
    erros = [] if erros is None else erros
    return {**discos(avisados), **perguntas_velhas(), **parados_com_relatorio(avisados, erros), **finais_sem_conferir(avisados, erros)}


def rodada(chief):
    avisados, erros = ja_avisados(), []
    agora = itens(avisados, erros)
    novos = {item: texto for item, texto in agora.items() if texto and item not in avisados}
    vigia = crew.module("crew_vigia")
    linhas = [vigia.aviso(dict(kind="prazo", worker=item.removeprefix(PARADO) if item.startswith(PARADO) else "chief", item=item), texto) for item, texto in novos.items()]
    if linhas and not vigia.avisar(chief, linhas):
        agora = {item: texto for item, texto in agora.items() if item not in novos}
    guardados = {*agora, *(item for item in avisados if item.startswith(FINAL))}
    crew.write_text(arquivo(), json.dumps(dict(avisados=sorted(guardados)), ensure_ascii=False))
    return "; ".join(erros)
