import re

Fail = None
crew = None

HORA, LOTE, CALADO = "na hora", "em lote", "calado"
LOTE_SEGUNDOS = 15 * 60
EM_LOTE = {"pr_ready_review", "pr_ready_merge", "pr_orfa", "handoff"}
CALADOS = {"main_verde", "maquina_voltou"}
NAO_ACORDAM = {
    "turn_ended", "spawned", "closed", "told", "decision_answered", "told_chief", "pesado", "resumed", "chief_resumed",
    "secondmate_acordado", "secondmate_rerun", "secondmate_mesclou"}
REVISAO_ENTREGUE = re.compile(r"(CLEAN|ACHADOS) em ")
FILA_ANDA_SOZINHA = re.compile(
    r"(?:(?:VPS|PC|Mac): )?(?:sem Folga no [^:]+: )?(?:respiro: |carga alta no |cota perto do limite: |memória: |processador: )")
RESULTADO_FEITO = re.compile(r"^\W*resultado\W+feito\b(?!\s*\|)", re.I | re.M)


def tem_regra(tipo):
    return tipo in NAO_ACORDAM | {"report_written"} | set().union(*crew.module("crew_vigia").ACORDAM.values())


def relatados(eventos):
    nomes = set()
    for evento in eventos:
        anotar_relatado(nomes, evento)
    return nomes


def anotar_relatado(nomes, evento):
    if evento and evento["kind"] == "report_written":
        nomes.add(evento["worker"])
    elif evento and evento["kind"] == "spawned":
        nomes.discard(evento["worker"])


def relatorio_feito(evento):
    try:
        texto = crew.file_text(evento.get("report") or "")
    except ValueError:
        return False
    return bool(RESULTADO_FEITO.search(texto)) and not crew.module("crew_acorda").pergunta_no_relatorio(texto)


def fila_anda_sozinha(evento):
    return all(map(FILA_ANDA_SOZINHA.match, (evento.get("motivo") or "").split("; ")))


ESPERA_SE = {
    "revisao_auto": lambda evento: REVISAO_ENTREGUE.match(evento.get("resultado") or ""),
    "fila_espera": fila_anda_sozinha,
    "report_written": relatorio_feito,
}


def destino(evento, com_relatorio):
    tipo = evento["kind"]
    if tipo == "merged":
        return CALADO if evento["worker"] in com_relatorio else LOTE
    if tipo in CALADOS:
        return CALADO
    if tipo in EM_LOTE or (tipo in ESPERA_SE and ESPERA_SE[tipo](evento)):
        return LOTE
    return HORA
