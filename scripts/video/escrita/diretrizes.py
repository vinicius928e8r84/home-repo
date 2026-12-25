import re
from itertools import groupby, pairwise

from scripts.video import voz_regras as limites
from scripts.video.escrita import repetida

DA_CONVERSA = {
    "en": re.compile(r"(?:^|[,.] )(?:right|you know|you know what i mean|make sense|makes sense|get it|okay|see)\?$", re.I),
    "pt": re.compile(r"(?:^|[,.] )(?:né|sabe|entende|entendeu|faz sentido|certo|viu|tá)\?$", re.I),
}
ENIGMA = {
    "en": re.compile(r"^(?:so |but |and |okay,? )?(?:why|how come)\b", re.I),
    "pt": re.compile(r"^(?:então |mas |e )?por ?qu[eê]\b", re.I),
}
ADVERBIO = {
    "en": re.compile(r"\b(?:very|quite|\w{3,}ly)\b", re.I),
    "pt": re.compile(r"\b\w{3,}mente\b", re.I),
}
NAO_E_ADVERBIO = {
    "en": frozenset("only early family reply apply supply rely july daily weekly monthly yearly friendly ugly silly likely assembly multiply italy imply comply anomaly fly lovely lonely costly elderly orderly".split()),
    "pt": frozenset("mente semente somente demente clemente".split()),
}
MANDA_IMAGINAR = {
    "en": re.compile(r"\b(?:imagine|visualize|picture (?:this|yourself|a|an|the))\b", re.I),
    "pt": re.compile(r"\b(?:imagin[ae](?:-se)?|visualize)\b", re.I),
}
COM_QUEM_LE = {
    "en": re.compile(r"\b(?:you|your|yours|yourself)\b|\byou'", re.I),
    "pt": re.compile(r"\b(?:você|seu|sua|seus|suas|te|contigo)\b", re.I),
}
LIGA = {
    "en": re.compile(r"^(?:so|and|but|because|then|now|or|plus|also|still|instead|before|after|when|if|that's|which|here)\b|\b(?:it|its|this|that|these|those|they|them|there|he|she|one|ones|both|same|other|another)\b|\b(?:it|that|they)'", re.I),
    "pt": re.compile(r"^(?:então|e|mas|porque|aí|agora|ou|também|só que|depois|antes|quando|se|daí|por isso)\b|\b(?:isso|isto|esse|essa|esses|essas|este|esta|ele|ela|eles|elas|lá|ali|mesmo|mesma|outro|outra)\b", re.I),
}


def _da_mesma_linha(frase):
    return frase.onde


def paragrafo_curto(frases, _idioma):
    n = 0
    for _onde, grupo in groupby(frases, _da_mesma_linha):
        partes = list(grupo)
        tamanho = len(" ".join(f.texto for f in partes))
        if len(partes) > 1 and tamanho > limites.ESCRITA_LETRAS_POR_PARAGRAFO:
            yield n, f"parágrafo de {tamanho} letras (aviso acima de {limites.ESCRITA_LETRAS_POR_PARAGRAFO}, cerca de duas linhas)", "abra um parágrafo novo na segunda ideia"
        n += len(partes)


def pergunta(frase, idioma):
    limpa = frase.rstrip("\"'”’")
    if limpa.endswith("?") and not DA_CONVERSA[idioma].search(limpa) and not ENIGMA[idioma].search(limpa):
        yield "pergunta que não é da conversa nem enigma", "diga a resposta como fato, ou deixe só se quem lê ainda não sabe e vai querer saber"


def adverbio(frase, idioma):
    achados = [m.group() for m in ADVERBIO[idioma].finditer(frase) if m.group().lower() not in NAO_E_ADVERBIO[idioma]]
    if achados:
        yield "advérbio: " + ", ".join(achados), "tire, ou troque por um verbo ou número que mostre a mesma coisa"


def manda_imaginar(frase, idioma):
    achado = MANDA_IMAGINAR[idioma].search(frase)
    if achado:
        yield f"manda imaginar: “{achado.group()}”", "conte a cena já acontecendo: “You open the oven and …”"


def conversa(frases, idioma):
    com = [n for n, f in enumerate(frases) if COM_QUEM_LE[idioma].search(f)]
    if not com and len(frases) >= limites.ESCRITA_CONVERSA_A_PARTIR_DE:
        yield 0, "o texto não fala com quem lê nenhuma vez", "ponha a pessoa na história: “you”, “your”"
    for antes, depois in pairwise([-1, *com, len(frases)] if com else []):
        if depois - antes - 1 >= limites.ESCRITA_SEGUIDAS_SEM_VOCE:
            yield antes + 1, f"{depois - antes - 1} frases seguidas sem falar com quem lê", "diga onde isso acontece com a pessoa: “your repo”, “your agent”"


def _puxa(antes, frase, idioma):
    return bool(LIGA[idioma].search(frase)) or bool(repetida.conteudo(antes, idioma) & repetida.conteudo(frase, idioma))


def sem_ponte(frases, idioma):
    soltas = [n > 0 and not _puxa(frases[n - 1], f, idioma) for n, f in enumerate(frases)]
    for n in range(1, len(frases)):
        if soltas[n] and soltas[n - 1] and not (n > 1 and soltas[n - 2]):
            yield n, "duas ideias seguidas sem ponte com a anterior", "comece retomando o que veio antes: “so”, “because”, “that”"
