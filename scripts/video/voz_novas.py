import re
import textwrap

from scripts.video import voz_regras as regras
from scripts.video.voz_texto import Achado, palavras

TRAVA_DA_REGRA = {"reducao": "fala-reduzida", "ligacao": "ligacoes-marcadas", "faixa": "faixa-legivel", "passo-novo": "passo-novo-por-ponto"}
LITERAL = re.compile(r"`[^`]*`|\"[^\"]*\"|(?<!\w)/[\w-]+")
PADROES = tuple((forma, curta, depois, re.compile(r"(?<![a-z'])" + r"\s+".join(map(re.escape, forma.split())) + r"(?![a-z'])")) for forma, curta, depois in regras.REDUCOES)


def reducoes_possiveis(frase):
    limpa = LITERAL.sub(" ", frase).lower().replace("’", "'")
    achados = []
    for forma, curta, depois, padrao in PADROES:
        for achou in padrao.finditer(limpa):
            antes, adiante = palavras(limpa[:achou.start()])[-1:], palavras(limpa[achou.end():])[:1]
            if (adiante and adiante[0] in depois) or (forma in ("kind of", "sort of") and antes and antes[0] in regras.ANTES_DE_SUBSTANTIVO):
                continue
            achados.append((forma, curta))
    return achados


def reducoes(onde, frase):
    return [Achado(onde, "reducao", f"'{forma}' soa como '{curta}' na fala dele: {frase}") for forma, curta in reducoes_possiveis(frase)]


def e_portugues(texto):
    todas = palavras(texto.lower()) or []
    if not todas:
        return False
    return any(c in texto.lower() for c in regras.ACENTOS_DO_PORTUGUES) or sum(1 for p in todas if p in regras.PORTUGUES) / len(todas) >= regras.PORTUGUES_MAXIMO


def ingles(onde, campo, texto):
    if isinstance(texto, str) and e_portugues(texto):
        return [Achado(onde, "ingles", f"{campo} não está em inglês, e o vídeo todo é em inglês: {texto}")]
    return []


def linhas_da_faixa(frases):
    return sum(len(textwrap.wrap(frase, regras.LINHA_DA_FAIXA)) or 1 for frase in frases)


def faixa(onde, frases):
    linhas = linhas_da_faixa(frases)
    if linhas > regras.LINHAS_DA_FAIXA:
        return [Achado(onde, "faixa", f"o ponto ocupa {linhas} linhas de {regras.LINHA_DA_FAIXA} letras na faixa, acima de {regras.LINHAS_DA_FAIXA}: não cabe em letra legível")]
    if linhas < regras.LINHAS_MINIMAS_DA_FAIXA:
        return [Achado(onde, "faixa", f"o ponto ocupa {linhas} linhas de {regras.LINHA_DA_FAIXA} letras na faixa, abaixo de {regras.LINHAS_MINIMAS_DA_FAIXA}: a faixa mostra o ponto inteiro, não uma frase solta")]
    return []


def ligacoes_possiveis(frase):
    pares = []
    for pedaco in re.split(r"[,.?:;!()\"]", frase.lower()):
        todas = palavras(pedaco)
        pares += [(a, b) for a, b in zip(todas, todas[1:]) if a[-1] not in "aeiou'" and a[-1].isalpha() and b[0] in "aeiou"]
    return pares


def ligacao(onde, frase, entrada):
    if not ligacoes_possiveis(frase):
        return []
    marcadas = (entrada or {}).get("ligacoes") if isinstance(entrada, dict) else None
    if isinstance(marcadas, list) and marcadas:
        return []
    return [Achado(onde, "ligacao", f"frase com ligação de fala corrida e nenhuma ligação marcada: {frase}")]
