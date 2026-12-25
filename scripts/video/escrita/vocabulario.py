import re

CONJUGADAS = {
    "en": (
        ("utiliz", "us", "e es ed ing"), ("facilitat", "help", "e: es:s ed ing"),
        ("assist", "help", ": s ed ing"), ("commenc", "start", "e: es:s ed ing"), ("demonstrat", "show", "e: es:s ed ing"),
        ("obtain", "get", ": s"), ("terminat", "end", "e: es:s ed ing"), ("initiat", "start", "e: es:s ed ing"),
        ("endeavor", "try", ":"),
    ),
    "pt": (
        ("utiliz", "us", "ar a am ou aram ando ado ada ados adas e em"), ("demonstr", "mostr", "ar a am ou aram ando ado ada e em"),
        ("auxili", "ajud", "ar a am ou aram ando ado ada e em"), ("finaliz", "termin", "ar a am ou aram ando ado ada e em"),
        ("necessit", "precis", "ar a am ou aram ando e em"), ("ocasion", "caus", "ar a am ou aram ando ado ada e em"),
        ("disponibiliz", "d", "ar"), ("aguard", "esper", "ar a am ou aram ando e em"),
    ),
}
EXATAS = {
    "en": {
        "utilization": "use", "purchased": "bought", "purchasing": "buying", "an additional": "another", "a sufficient": "enough", "a sufficient amount of": "enough", "a sufficient number of": "enough", "in order to": "to", "prior to": "before", "additionally": "also", "numerous": "many",
        "subsequently": "later", "subsequent": "later", "sufficient": "enough", "approximately": "about", "regarding": "about",
        "furthermore": "also", "in the event of": "if there is", "due to the fact that": "because",
        "with the exception of": "except for",
        "in addition": "also", "in addition to": "besides", "methodology": "method",
    },
    "pt": {
        "realizar": "fazer", "realiza": "faz", "realizam": "fazem", "realizou": "fez", "realizado": "feito", "realizada": "feita",
        "efetuar": "fazer", "efetua": "faz", "efetuou": "fez", "possui": "tem", "possuem": "têm", "possuir": "ter",
        "visualizar": "ver", "visualiza": "vê", "visualizou": "viu", "solicitar": "pedir",
        "solicita": "pede", "solicitou": "pediu", "posteriormente": "depois", "anteriormente": "antes",
        "aproximadamente": "cerca de", "aproximadamente à": "por volta da", "aproximadamente às": "por volta das", "aproximadamente ao": "por volta do", "entretanto": "mas", "contudo": "mas", "todavia": "mas", "somente": "só", "a fim de": "para",
        "com o objetivo de": "para", "com o intuito de": "para", "através do": "pelo", "através da": "pela", "através de": "por",
        "no momento em que": "quando", "devido ao fato de que": "porque", "diversos": "vários", "diversas": "várias",
        "funcionalidade": "função", "funcionalidades": "funções", "adicionalmente": "além disso",
    },
}


def _formas(raiz, curta, finais):
    for final in finais.split(" "):
        velho, separador, novo = final.partition(":")
        yield raiz + velho, curta + (novo if separador else velho)


def _tabela(idioma):
    tabela = dict(EXATAS[idioma])
    for raiz, curta, finais in CONJUGADAS[idioma]:
        tabela.update(_formas(raiz, curta, finais))
    return tabela


TROCAS = {idioma: _tabela(idioma) for idioma in EXATAS}
PADROES = {
    idioma: re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(p) for p in sorted(tabela, key=len, reverse=True)) + r")(?![\w-])", re.IGNORECASE)
    for idioma, tabela in TROCAS.items()
}


CITADO = re.compile(r"[\"“][^\"”]*[\"”]|`[^`]*`")


def _com_a_caixa(velha, nova):
    return nova[:1].upper() + nova[1:] if velha[:1].isupper() else nova


def trocar(frase, idioma):
    tabela = TROCAS[idioma]
    pares = []
    citados = [c.span() for c in CITADO.finditer(frase)]

    def troca(achado):
        if any(inicio <= achado.start() < fim for inicio, fim in citados):
            return achado.group()
        nova = _com_a_caixa(achado.group(), tabela[achado.group().lower()])
        pares.append((achado.group(), nova))
        return nova

    return PADROES[idioma].sub(troca, frase), pares
