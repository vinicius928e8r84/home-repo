import re
import unicodedata

SEGREDOS = (
    re.compile(r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:gh[pousr]|github_pat|rpa|hf|xox[abp]|glpat)[-_][A-Za-z0-9_-]{16,}"),
    re.compile(r"\bAIza[\w-]{30,}"),
    re.compile(r"\beyJ[\w-]{10,}\.[\w-]{10,}(?:\.[\w-]+)?"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
    re.compile(r"\b(?:4/0A|1//0|ya29\.|GOCSPX-)[\w.-]{16,}"),
    re.compile(r"(?<![\w/.=-])(?=[A-Za-z_-]*\d)(?=[\d_-]*[A-Za-z])[A-Za-z0-9_]{32,}(?![\w/.-])"),
    re.compile(r"(?<![\w/.=-])(?=[\w-]*[a-z])(?=[\w-]*[A-Z])(?=(?:[\w-]*?\d){3})[\w-]{32,}(?![\w/.])"),
)
SENHA = re.compile(r"(?i)\b(senha|password|token|secret|api[ _-]?key)(\s*(?:[:=]|é)\s*)(?=[^\s\"',]*\d)[^\s\"',]{6,}")
NA_URL = re.compile(r"(?i)([?&#](?:\w*token|key|api_?key|code|state|sig|signature|secret)=)[^&#\s]+")
EMAIL = re.compile(r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")
TELEFONE = re.compile(
    r"(?<![\w/])(?:\+\d[\d ()-]{8,}\d|\(\d{2}\)\s?9?\d{4}[ -]?\d{4}|\d{2}\s9\d{4}[ -]?\d{4})(?!\w)"
)
INTIMO = {
    "saúde": r"medic[oa]s?|remedios?|doen[cç]as?|doente|ansiedade|ansios[oa]|depress\w+|terapia|terapeuta|psic[oó]log\w+"
    r"|psiquiatr\w+|hospital|cirurgia|exames? de|insonia|tdah|autis\w+",
    "família": r"meu pai|minha mae|meus pais|meu irmao|minha irma|meu filho|minha filha|minha familia|minha avo|meu avo"
    r"|meu tio|minha tia|meu primo|minha prima",
    "relacionamento": r"namorad[oa]|minha esposa|meu marido|minha mulher|minha ex|casamento|divorcio|relacionamento",
    "dinheiro": r"dinheiro|salarios?|dividas?|aluguel|boletos?|minha renda|conta bancaria|emprestimo|usdt|(?:conseguir|ganhar) [^ ]+ (?:dolar\w*|reais)|money|debt|broke",
}


def dobrar(texto):
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(letra for letra in decomposto if not unicodedata.combining(letra)).casefold()


TEMAS = {tema: re.compile(rf"\b(?:{dobrar(termos)})\b") for tema, termos in INTIMO.items()}


def sem_segredo(texto):
    for padrao in SEGREDOS:
        texto = padrao.sub("[segredo]", texto)
    texto = NA_URL.sub(r"\1[segredo]", texto)
    return SENHA.sub(r"\1\2[segredo]", texto)


def trocador(nomes):
    nomes = sorted({nome.strip() for nome in nomes if nome.strip()}, key=len, reverse=True)
    padrao = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, nomes))})(?!\w)", re.I) if nomes else None

    def trocar(texto):
        texto = TELEFONE.sub("[telefone]", EMAIL.sub("[email]", texto))
        return padrao.sub("[pessoa]", texto) if padrao else texto

    return trocar


def temas_intimos(texto):
    simples = dobrar(texto)
    return [tema for tema, padrao in TEMAS.items() if padrao.search(simples)]
