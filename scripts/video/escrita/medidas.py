import re

from scripts.video.voz_regras import ACENTOS_DO_PORTUGUES, PORTUGUES

PALAVRA = re.compile(r"[^\W_]+(?:['’./:_@*-]+[^\W_]+)*")
NOME_DE_ARQUIVO = re.compile(r"[./:_@*\d]")
INGLES = frozenset("the and you your is are of to it that this for with in on so we i be have not can".split())
LADO_MINIMO = 5
SUJEITO = {
    "en": r"(?:i|you|we|they|he|she|it|there|i'm|you're|we're|they're|it's|there's|nothing|nobody)",
    "pt": r"(?:eu|você|vocês|ele|ela|eles|elas|nós|a gente|isso|isto|ninguém|nada)",
}
ARTIGO = {"en": r"(?:the|a|an|my|your|our|their|each|every|this|that|these|if|when|now)", "pt": r"(?:o|a|os|as|um|uma|seu|sua|cada|este|esta|esse|essa|se|quando)"}
LIGACAO = {"en": r"(?:and then|and|but|so(?! that))", "pt": r"(?:e|mas|então|por isso|só que)"}
SUBORDINA = {
    "en": re.compile(
        r"\b(?:which|who|whom|whose|although|though|while|whereas|unless|until|whenever|wherever|where|when|if|what|whether|how)\b"
        r"|\bthat(?= (?:i|you|we|they|he|she|it|the|a|an|your|my|our|is|are|was|were|has|have|can|could|would|will)\b)",
        re.IGNORECASE,
    ),
    "pt": re.compile(r"\b(?:que|qual|quais|cujo|cuja|cujos|cujas|onde|quando|embora|enquanto|caso|se(?= (?:o|a|os|as|você|ele|ela|houver|for|um|uma|não)\b))\b", re.IGNORECASE),
}
NAO_SUBORDINA = re.compile(r"\b(?:mais|menos|maior|menor|melhor|pior|antes|depois) (?:do )?que\b|\bo que\b(?=\?)|\bpor ?que\b|\bsó que\b|\bdo que\b|\bas what\b|\b(?:what|how|where|when|which|whether) to\b", re.IGNORECASE)
EM_LISTA = re.compile(r"(?:[,;(]|\b(?:and|or|e|ou|nem))\s*(?:[ao]s?\s+)?$", re.IGNORECASE)
ENUMERA = re.compile(r"(?:^|\s)\(?\d+\)\s")
JUNCAO = {
    idioma: re.compile(
        rf"(?:;\s+(?:{LIGACAO[idioma]}\s+)?|:\s+(?={SUJEITO[idioma]}\b)|,\s+{LIGACAO[idioma]}\s+(?={SUJEITO[idioma]}\b|{ARTIGO[idioma]}\b)|\s+{LIGACAO[idioma]}\s+(?={SUJEITO[idioma]}\b))",
        re.IGNORECASE,
    )
    for idioma in SUJEITO
}
FORTES = frozenset("aeoáéóâêôãõà")
FRACAS = frozenset("iu")
FRACAS_COM_ACENTO = frozenset("íúü")


def palavras(texto):
    return PALAVRA.findall(texto)


def idioma_do_texto(texto):
    todas = [p.lower() for p in palavras(texto)]
    pt = sum(p in PORTUGUES or p in {"o", "e", "de", "do", "da", "em", "um"} or any(a in p for a in ACENTOS_DO_PORTUGUES) for p in todas)
    return "pt" if pt > sum(p in INGLES for p in todas) else "en"


def _silabas_en(palavra):
    grupos = len(re.findall(r"[aeiouy]+", palavra)) + len(re.findall(r"crea|area|iat|io(?!n)", palavra))
    if re.search(r"(?:[^aeiouyl]|[aeiouy]l)e$|[^aeiouytd]ed$|[^aeiouycgsxz]es$", palavra) and grupos > 1:
        grupos -= 1
    return max(1, grupos)


def _conta_a_fraca(palavra, n):
    antes, depois = palavra[n - 1:n], palavra[n + 1:n + 2]
    if antes == "u" and palavra[n - 2:n - 1] in ("q", "g"):
        antes = ""
    if (antes and antes in "qg" and palavra[n] == "u" and depois) or (antes and antes in FORTES | FRACAS):
        return False
    no_fim = n + 2 >= len(palavra.rstrip("s"))
    return not (depois and depois in FORTES and no_fim and re.search(r"[áéíóúâêô]", palavra))


def _silabas_pt(palavra):
    total = 0
    for n, letra in enumerate(palavra):
        if letra in FORTES or letra in FRACAS_COM_ACENTO:
            total += palavra[n - 1:n] not in ("ã", "õ") or n == 0
        elif letra in FRACAS:
            total += _conta_a_fraca(palavra, n)
    return max(1, total)


def silabas(palavra, idioma):
    return _silabas_en(palavra.lower()) if idioma == "en" else _silabas_pt(palavra.lower())


def nivel(frases, idioma):
    por_frase = [ps for ps in ([p for p in palavras(f) if not NOME_DE_ARQUIVO.search(p)] for f in frases) if ps]
    todas = [p for ps in por_frase for p in ps]
    if not todas:
        return 0.0
    por_sentenca = len(todas) / len(por_frase)
    por_palavra = sum(silabas(p, idioma) for p in todas) / len(todas)
    if idioma == "en":
        return 0.39 * por_sentenca + 11.8 * por_palavra - 15.59
    return 0.36 * por_sentenca + 10.4 * por_palavra - 18


def encaixes(frase, idioma):
    limpa = NAO_SUBORDINA.sub(" ", frase)
    fundos, vistos = [], set()
    for achado in SUBORDINA[idioma].finditer(limpa):
        conectivo = achado.group().lower()
        if conectivo in vistos and EM_LISTA.search(limpa[: achado.start()]):
            continue
        vistos.add(conectivo)
        fundos.append(conectivo)
    return fundos


def _maiuscula(texto):
    return texto[:1].upper() + texto[1:]


def _abre_e_nao_fecha(texto):
    return texto.count("(") > texto.count(")") or texto.count("“") > texto.count("”") or texto.count('"') % 2 == 1


def cortar(frase, idioma):
    meio = len(palavras(frase)) / 2
    melhor = None
    for juncao in JUNCAO[idioma].finditer(frase):
        inicio = juncao.start()
        esquerda, direita = frase[:inicio], frase[inicio:].lstrip(",;: ")
        if _abre_e_nao_fecha(esquerda) or ENUMERA.search(esquerda):
            continue
        lados = len(palavras(esquerda)), len(palavras(direita))
        if min(lados) >= LADO_MINIMO and (melhor is None or abs(lados[0] - meio) < melhor[0]):
            melhor = abs(lados[0] - meio), f"{esquerda}. {_maiuscula(direita)}"
    return melhor[1] if melhor else None
