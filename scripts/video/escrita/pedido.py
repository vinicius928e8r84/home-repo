import re

from scripts.video.escrita import do_dono

ORDEM_GRITADA = re.compile(r"\b(?:MUST|SHALL|NEVER|ALWAYS|ONLY|REQUIRED|DO NOT|NOT|DEVE|NUNCA|SEMPRE|SOMENTE|NÃO)\b")
ROTULO = re.compile(r"\b(?:(?:hard |acceptance )?(?:constraints?|criteria|requirements?)|output(?: format)?|deliverables?|restrições|requisitos|critérios de aceite|formato de saída)(?= ?:)", re.I)
ITEM_NO_MEIO = re.compile(r"\(\d\)")
CODIGO = (*do_dono.DETALHES, (re.compile(r"=>|(?<![/\w.])[a-z]\w+(?:\.(?!md\b|com\b|dev\b|io\b|ai\b)[a-z]\w*)+\b(?!\()"), "trecho de código"))


def formal(frase, _idioma):
    achados = [m.group() for padrao in (ORDEM_GRITADA, ROTULO) for m in padrao.finditer(frase)]
    itens = ITEM_NO_MEIO.findall(frase)
    achados += [" ".join(itens)] if len(itens) > 1 else []
    if achados:
        yield "o pedido parece formulário: " + ", ".join(f"“{a}”" for a in achados), "peça como pediria a uma pessoa inteligente, em frases normais"


def codigo(frase, _idioma):
    achados = [f"{nome} “{m.group()}”" for padrao, nome in CODIGO for m in padrao.finditer(frase)]
    if achados:
        yield "detalhe do repo dele no pedido: " + ", ".join(achados), "diga o que acontece para quem usa; o agente acha o lugar no código"
