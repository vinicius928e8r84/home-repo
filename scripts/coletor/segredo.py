import re
from itertools import pairwise

FORA = "[segredo]"
MISTURADO = r"(?=[\w-]*(?:\d|[a-z][A-Z]))"
PEDACO = r"(?=[\w+/-]*[a-z])(?=[\w+/-]*[A-Z])(?=[\w+/-]*\d)[\w+/-]{8,}(?![\w=:])"
RESTO = rf"(?:[ \t]*(?:\\*\r?\n|\\+n)[ \t>|]*{PEDACO})*"

CHAVE_PRIVADA = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)", re.S
)
CONHECIDAS = (
    re.compile(
        r"\b(?:gh[pousr]_|github_pat_|glpat-|npm_|sk-ant-|sk-proj-|[spr]k_live_|[spr]k_test_|xox[a-z]-|xapp-|AIza)"
        rf"[\w-]{{6,}}{RESTO}"
    ),
    re.compile(rf"\b(?:[spr]k|rpa|hf|r8|gsk|xai|pplx|tskey|dop_v1)[-_]{MISTURADO}[\w-]{{16,}}{RESTO}"),
    re.compile(r"\beyJ[\w-]{10,}(?:\s*\.[\w-]{10,}){0,2}"),
    re.compile(r"\b(?:4/0A|1//0|ya29\.|GOCSPX-|SG\.)[\w.-]{16,}"),
    re.compile(r"\b(?:AKIA|ASIA|AROA|AIDA)[A-Z0-9]{16}\b"),
    re.compile(r"(?<!\d)\d{8,10}:AA[\w-]{30,}"),
)
GANCHO = re.compile(r"((?:hooks\.slack\.com/(?:services|workflows)|discord(?:app)?\.com/api/webhooks)/)[\w/-]+")
SENHA_NA_URL = re.compile(r"(://[^\s/:@]{0,200}:)(?!\[segredo\])[^\s/?#@]+(?=@)")
CHAVE_NA_URL = re.compile(r"(://)[^\s/:@\[]{20,}(?=@)")
PARAMETRO = re.compile(r"(?i)([?&#](?:\w{0,40}token|key|api_?key|code|state|sig|signature|secret)=)(?!\[segredo\])[^&#\s\"'\\]+")
CABECALHO = re.compile(r"(?i)\b(bearer|basic)(\s+)(?=[\w.+/~-]*\d)[\w.+/~-]{16,}=*")
COOKIE = re.compile(r"(?i)\b((?:set-)?cookie\s*:\s*)[\w.-]+=[^\n]*")

DE_SENHA = r"senhas?|password|passwd|passphrase|pwd"
DE_CHAVE = r"token|secret|segredo|credential|api[ _-]?key|access[_-]?key|private[_-]?key|session_?id"
NOME = rf"(?<!\w)(?:\w{{0,40}}(?:{DE_SENHA}|{DE_CHAVE})(?:_\w{{0,20}})?|(?-i:[A-Z][A-Z0-9_]{{0,40}}_(?:KEY|PASS)))"
VAGO = r"(?!\[segredo\]|\$|<|\{|(?:true|false|null|none)\b)"
ENTRE_ASPAS = re.compile(rf"(?i)({NOME}(?P<aspas>\\*[\"'])?\s*[:=]\s*(?P<abre>\\*[\"']))(?!\[segredo\])[^\"'\\\n]{{4,}}(?=(?P=abre))")
DE_VARIAVEL = re.compile(rf"(?i)({NOME}=){VAGO}(?=[^\s\"',;]*[^\W_])[^\s\"',;\\]{{4,}}{RESTO}")
COM_NUMERO = re.compile(
    rf"(?i)(\b(?:{DE_SENHA}|{DE_CHAVE})(?:_\w{{0,20}})?\s*(?:[:=]|\bé)\s*){VAGO}(?=[^\s\"',;]*\d)(?=[^\s\"',;]*[^\W\d_])[^\s\"',;\\]{{6,}}"
)
SENHA_DITA = re.compile(
    rf"(?i)(\b(?:{DE_SENHA})(?:\s+(?!é\b)[^\W\d]{{1,15}}){{0,4}}\s*(?:[:=]|\bé|\s)\s*){VAGO}(?=[^\s\"',;]*\d)(?=[^\s\"',;]*[^\W\d_])[^\s\"',;\\:]{{8,}}"
)
SENHA_SO_DE_LETRAS = re.compile(rf"(?im)(\b(?:{DE_SENHA})\s*[:=]\s*)([a-z]{{8,}})(?=[.!]?\s*$)")
COMUNS = {"obrigatoria", "temporaria", "esquecida", "compartilhada", "desnecessaria", "incorreta", "nenhuma", "qualquer"}
COMUNS |= {"required", "missing", "optional", "invalida", "atualizada"}

SOLTA = re.compile(r"(?<![\w/.+-])(?!//)[\w+/-]{32,}")
DOCUMENTO = re.compile(r"(?<![\w.-])(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{4}[ .-]?\d{4}[ .-]?\d{4}[ .-]?\d{4})(?![\w-])")
SEPARADOR = re.compile(r"[-_/+]")
TROCAS_MINIMAS = {True: 0.35, False: 0.2}
PARTE_MINIMA = {True: 12, False: 20}
ALGARISMOS_MINIMOS = 3


def _classe(letra):
    return "9" if letra.isdigit() else "A" if letra.isupper() else "a"


def _parece_sorteada(trecho):
    if not trecho.isascii():
        return False
    algarismos = sum(map(str.isdigit, trecho))
    if algarismos < (1 if "/" in trecho or "+" in trecho else ALGARISMOS_MINIMOS):
        return False
    parte = max(SEPARADOR.split(trecho), key=len)
    mista = parte != parte.lower() and parte != parte.upper()
    if len(parte) < PARTE_MINIMA[mista]:
        return False
    trocas = sum(_classe(uma) != _classe(outra) for uma, outra in pairwise(parte))
    return trocas / len(parte) >= TROCAS_MINIMAS[mista]


def _tirar_solta(achado):
    return FORA if _parece_sorteada(achado[0]) else achado[0]


def _tirar_senha_de_letras(achado):
    return achado[0] if achado[2].casefold() in COMUNS else achado[1] + FORA


def sem_segredo(texto):
    texto = CHAVE_PRIVADA.sub(FORA, texto)
    for padrao in (GANCHO, SENHA_NA_URL, CHAVE_NA_URL, COOKIE):
        texto = padrao.sub(rf"\1{FORA}", texto)
    for padrao in CONHECIDAS:
        texto = padrao.sub(FORA, texto)
    texto = CABECALHO.sub(rf"\1\2{FORA}", texto)
    for padrao in (PARAMETRO, ENTRE_ASPAS, DE_VARIAVEL, COM_NUMERO, SENHA_DITA):
        texto = padrao.sub(rf"\1{FORA}", texto)
    texto = SENHA_SO_DE_LETRAS.sub(_tirar_senha_de_letras, texto)
    return DOCUMENTO.sub("[documento]", SOLTA.sub(_tirar_solta, texto))
