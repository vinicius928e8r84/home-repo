import re
from typing import NamedTuple

from scripts.video import voz_regras as regras

ANTIGAS = ("nunca-diria", "sinal", "emoji", "conectivo", "telegrafica", "folego", "lista-falada")


class Achado(NamedTuple):
    onde: str
    regra: str
    detalhe: str


def palavras(texto):
    return re.findall(r"[a-z0-9']+", texto.lower())


def tem_sequencia(todas, trecho):
    tamanho = len(trecho)
    return tamanho > 0 and any(todas[i:i + tamanho] == trecho for i in range(len(todas) - tamanho + 1))


def _unir(forma):
    return r"\s+".join(re.escape(parte) for parte in forma.split())


def _padrao_de_negacao(forma):
    return re.compile(r"(?<![a-z'])(?P<forma>" + _unir(forma) + r")(?![a-z'])", re.IGNORECASE)


def _padrao_de_afirmacao(forma, depois_de=r"(?<![a-z'])"):
    fim_de_oracao = r"(?!\s*(?:[,.?:;]|$))"
    return re.compile(depois_de + "(?P<forma>" + _unir(forma) + r")(?![a-z'])" + fim_de_oracao, re.IGNORECASE)


NUNCA_PADROES = tuple(
    (frase, re.compile(r"(?<![a-z])" + re.escape(frase) + r"(?![a-z])")) for frase in regras.NUNCA_DIRIA
)
APRESENTACAO_PADROES = tuple(
    (frase, re.compile(r"(?<![a-z'])" + _unir(frase) + r"(?![a-z'])", re.IGNORECASE)) for frase in regras.CARA_DE_APRESENTACAO
)
CONTRACOES = tuple(
    [(curta, _padrao_de_negacao(forma)) for forma, curta in regras.NEGACOES.items()]
    + [(curta, _padrao_de_afirmacao(forma)) for forma, curta in regras.AFIRMACOES.items()]
    + [
        (curta, _padrao_de_afirmacao(forma, regras.COMECO_DE_ORACAO))
        for forma, curta in regras.AFIRMACOES_NO_COMECO_DA_ORACAO.items()
    ]
)


def nunca_diria(onde, junto):
    minusculo = junto.lower()
    return [Achado(onde, "nunca-diria", f"nunca diria '{frase}'") for frase, padrao in NUNCA_PADROES if padrao.search(minusculo)]


def sinais(onde, junto):
    achados = [Achado(onde, "sinal", f"sinal '{sinal}'") for sinal in regras.SINAIS_PROIBIDOS if sinal in junto]
    if regras.EMOJI.search(junto):
        achados.append(Achado(onde, "emoji", "emoji"))
    return achados


def sem_conectivo(onde, junto):
    if set(palavras(junto)) & regras.CONECTIVOS:
        return []
    return [Achado(onde, "conectivo", "nenhum conectivo")]


def telegrafica(onde, frase):
    todas = palavras(frase)
    if len(todas) <= regras.FRASE_TELEGRAFICA_ATE and not set(todas) & regras.CONECTIVOS:
        return [Achado(onde, "telegrafica", f"frase telegráfica ({len(todas)} palavras): {frase}")]
    return []


def pedacos_de_folego(frase):
    return [(len(palavras(pedaco)), pedaco.strip()) for pedaco in re.split(regras.SEPARADORES_DE_FOLEGO, frase)]


def folego(onde, frase):
    return [
        Achado(onde, "folego", f"fôlego de {tamanho} palavras: {pedaco}")
        for tamanho, pedaco in pedacos_de_folego(frase)
        if tamanho > regras.FOLEGO_MAXIMO
    ]


def lista_falada(onde, modelo):
    curtas = [len(palavras(frase)) <= regras.LISTA_FALADA_ATE for frase in modelo]
    if any(curtas[k] and curtas[k + 1] for k in range(len(curtas) - 1)):
        return [Achado(onde, "lista-falada", "lista falada")]
    return []


def contracao(onde, frase):
    achou = [(m.start("forma"), curta, m.group("forma")) for curta, padrao in CONTRACOES for m in padrao.finditer(frase)]
    return [
        Achado(onde, "contracao", f"'{forma}' sem contração, diga '{curta}': {frase}")
        for _posicao, curta, forma in sorted(achou)
    ]


def frase_longa(onde, frase):
    tamanho = len(palavras(frase))
    if tamanho > regras.FRASE_LONGA_ACIMA_DE:
        return [Achado(onde, "frase-longa", f"frase de {tamanho} palavras, acima de {regras.FRASE_LONGA_ACIMA_DE}: {frase}")]
    return []


def apresentacao(onde, frase):
    return [
        Achado(onde, "apresentacao", f"cara de apresentação, '{expressao}': {frase}")
        for expressao, padrao in APRESENTACAO_PADROES
        if padrao.search(frase)
    ]
