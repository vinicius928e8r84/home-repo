import re

from scripts.video.roteiro_cenas import frases_de, frases_do_texto
from scripts.video.roteiro_termos import Achado

BASES = (
    "delete", "deepen", "refactor", "rewrite", "test", "fix", "merge", "rename", "remove", "simplify", "restructure",
    "extract", "split", "move", "replace", "improve", "clean", "write", "change", "inline", "collapse", "combine",
    "migrate", "update", "rework", "reorganize",
)
IRREGULARES = ("rewrote", "rewritten", "wrote", "written", "splitting")
ANCORAS_EXTRAS = (
    "run", "ran", "runs", "running", "see", "saw", "seen", "sees", "watch", "watched", "find", "found", "learn", "learned",
    "follow", "followed", "pick", "picked", "open", "opened", "choose", "chose", "use", "used", "try", "tried", "read",
    "check", "checked", "look", "looked", "make", "made", "take", "took", "get", "got", "ask", "asked", "tell", "told",
)
SUJEITO = re.compile(r"^you(?:'ve|'ll|'d|'re)?$")
MODIFICADORES = frozenset(
    "will would can could should must may might do does did have has had be been being am is are was were to then also just "
    "probably already now first next still really simply ever finally actually even always usually often later soon again "
    "easily quickly".split()
)
NEGACOES = frozenset(
    "can't cannot couldn't won't wouldn't don't doesn't didn't never not shouldn't haven't hasn't hadn't isn't aren't no longer".split()
)
LIGACOES = frozenset({"and", "or", "but", ","})
DETERMINANTES = frozenset("the a an your my each every all of small shallow deep whole entire real own".split())
OBJETOS = frozenset(
    "it them this that those these one ones everything code codebase module modules interface interfaces file files repo "
    "repository class classes function functions implementation implementations candidate candidates opportunity opportunities".split()
)
CABECAS = OBJETOS | {"each"}
JANELA_DA_ANCORA = 8
TOKENS = re.compile(r"[a-z]+(?:'[a-z]+)?|[,;:]")


def formas(base):
    if base.endswith("e"):
        return {base, base + "s", base + "d", base[:-1] + "ing"}
    if base.endswith("y"):
        return {base, base[:-1] + "ies", base[:-1] + "ied", base + "ing"}
    if base.endswith(("x", "ch", "sh")):
        return {base, base + "es", base + "ed", base + "ing"}
    return {base, base + "s", base + "ed", base + "ing"}


RESTRITOS = frozenset(forma for base in BASES for forma in formas(base)) | frozenset(IRREGULARES)
ANCORAS = RESTRITOS | frozenset(ANCORAS_EXTRAS)


def tokens_da(frase):
    return TOKENS.findall(frase.lower().replace("’", "'"))


def sujeito_da(tokens, posicao, limite=0):
    negado = False
    j = posicao - 1
    while j >= limite:
        t = tokens[j]
        if t in NEGACOES:
            negado = True
        elif SUJEITO.match(t):
            return j if not negado else None
        elif t in LIGACOES:
            ancora = next((k for k in range(j - 1, max(j - 1 - JANELA_DA_ANCORA, limite - 1), -1) if tokens[k] in ANCORAS), None)
            return None if ancora is None else sujeito_da(tokens, ancora, limite)
        elif t not in MODIFICADORES:
            return None
        j -= 1
    return None


def tem_objeto(tokens, verbo, sujeito):
    depois = [t for t in tokens[verbo + 1:verbo + 6] if t not in DETERMINANTES]
    antes = tokens[max(sujeito - 3, 0):sujeito]
    return bool(depois and depois[0] in OBJETOS) or bool(CABECAS & set(antes[-2:]))


def trabalho_do_espectador(frase):
    tokens = tokens_da(frase)
    achados = []
    for i, t in enumerate(tokens):
        if t not in RESTRITOS:
            continue
        sujeito = sujeito_da(tokens, i)
        if sujeito is not None and tem_objeto(tokens, i, sujeito):
            achados.append((tokens[sujeito], t))
    return achados


def quem_faz(cenas):
    achados = []
    for onde, texto in frases_de(cenas):
        for frase in frases_do_texto(texto):
            if frase.rstrip("\"')").endswith("?"):
                continue
            for sujeito, verbo in trabalho_do_espectador(frase)[:1]:
                achados.append(Achado(onde, "quem-faz", f"'{sujeito} ... {verbo}': quem assiste só rodou o skill e viu as oportunidades; quem apaga, aprofunda, refatora e testa é o agente (diga 'your agent', 'it'): {frase}"))
    return achados
