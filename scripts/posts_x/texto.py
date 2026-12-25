import hashlib
import re
import textwrap
import unicodedata

from scripts.coletor import segredo

LIMITE = 280
PESO_DO_LINK = 23
LETRAS_POR_LINHA_NO_CELULAR = 38
_ANTES_DO_FIM = r"(?=[.,;:!?)\]}\"'”’]*(?:\s|$))"
LINK = re.compile(
    r"https?://\S+?" + _ANTES_DO_FIM
    + r"|(?<![\w@-])(?:[\w-]+\.)+[a-z]{2,24}(?![\w-])(?:/\S*?" + _ANTES_DO_FIM + r")?",
    re.I,
)
PROIBIDOS = (
    ("travessão", re.compile(r"[\u2012-\u2015]| - |--")),
    ("ponto e vírgula", re.compile(";")),
    ("exclamação", re.compile("!")),
    ("hashtag", re.compile(r"(?<!\w)#\w")),
    ("emoji", re.compile("[\u2600-\u27bf\U0001f000-\U0001faff]")),
    ("palavra que ele não usa", re.compile(r"(?i)\b(?:frota|enxame|swarm|fleet)\b")),
)


def tamanho(texto):
    sem_links = LINK.sub("", texto)
    peso = sum(1 if ord(letra) <= 4351 else 2 for letra in sem_links)
    return peso + PESO_DO_LINK * len(LINK.findall(texto))


def tem_link(texto):
    return bool(LINK.search(texto))


def bloco_longo(texto):
    return any(
        "\n" in bloco or len(textwrap.wrap(bloco, LETRAS_POR_LINHA_NO_CELULAR)) > 2
        for bloco in texto.strip().split("\n\n")
    )


def problemas(texto):
    achados = [nome for nome, padrao in PROIBIDOS if padrao.search(texto)]
    if not texto.strip():
        achados.append("vazio")
    if texto.lstrip().startswith(("@", ".@")):
        achados.append("começa com @, e resposta a outra pessoa não passa por aqui")
    if tamanho(texto) > LIMITE:
        achados.append(f"{tamanho(texto)} caracteres, o limite é {LIMITE}")
    if bloco_longo(texto):
        achados.append("bloco com mais de 2 linhas no celular")
    if segredo.sem_segredo(texto) != texto:
        achados.append("parece ter segredo")
    if LINK.search(texto) and not igual(texto):
        achados.append("só link, sem texto")
    return achados


def selo(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


def composto(texto):
    return unicodedata.normalize("NFC", texto)


def igual(texto):
    return " ".join(palavra for palavra in composto(texto).lower().split() if not LINK.search(palavra))
