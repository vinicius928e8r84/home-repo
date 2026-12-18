from __future__ import annotations

import re

PAUSAS = {"/": "curta", "//": "longa"}
SETAS = {"↘": "desce", "↗": "sobe"}
ABRE = {"(": ("some", ")"), "[": ("flap", "]"), "{": ("trava", "}")}
ELO = re.compile(r"_(?:<([^>]+)>)?")
PECA = re.compile(r"§(\d+)$")


class MarcaInvalida(ValueError):
    pass


def partes(corpo: str) -> list[list[str]]:
    saida: list[list[str]] = []
    i = 0
    while i < len(corpo):
        c = corpo[i]
        if c == "^":
            if i + 1 >= len(corpo):
                raise MarcaInvalida(f"^ sem letra depois em {corpo!r}")
            saida.append(["tonica", corpo[i + 1]])
            i += 2
        elif c in ABRE:
            tipo, fecha = ABRE[c]
            fim = corpo.find(fecha, i)
            if fim < 0:
                raise MarcaInvalida(f"{c} sem {fecha} em {corpo!r}")
            saida.append([tipo, corpo[i + 1 : fim]])
            i = fim + 1
        else:
            if saida and saida[-1][0] == "":
                saida[-1][1] += c
            else:
                saida.append(["", c])
            i += 1
    return saida


def palavra(texto: str, elo: str | None) -> dict:
    fraca = forte = False
    while texto[:1] in ("~", "*"):
        fraca = fraca or texto[0] == "~"
        forte = forte or texto[0] == "*"
        texto = texto[1:]
    if not texto:
        raise MarcaInvalida("palavra vazia")
    ps = partes(texto)
    item = {"t": "".join(p[1] for p in ps), "p": ps}
    if fraca:
        item["fraca"] = True
    if forte:
        item["forte"] = True
    if elo is not None:
        item["elo"] = elo
    return item


def grupo(texto: str) -> list[dict]:
    saida = []
    elo: str | None = None
    pos = 0
    if texto.startswith("_"):
        achado = ELO.match(texto)
        elo = achado.group(1) or ""
        pos = achado.end()
    for achado in ELO.finditer(texto, pos):
        saida.append(palavra(texto[pos : achado.start()], elo))
        elo = achado.group(1) or ""
        pos = achado.end()
    saida.append(palavra(texto[pos:], elo))
    return saida


def linha(texto: str) -> list[dict]:
    saida: list[dict] = []
    for pedaco in texto.split():
        if pedaco in PAUSAS:
            saida.append({"pausa": PAUSAS[pedaco]})
        elif pedaco in SETAS:
            saida.append({"seta": SETAS[pedaco]})
        elif PECA.match(pedaco):
            saida.append({"peca": int(pedaco[1:])})
        else:
            saida.extend(grupo(pedaco))
    return saida


def palavras(itens: list[dict]) -> list[str]:
    return [i["t"] for i in itens if "t" in i]


def simples(linhas: list[str]) -> str:
    return " ".join(p for texto in linhas for p in palavras(linha(texto)))


def classes(itens: list[dict]) -> set[int]:
    achadas: set[int] = set()
    for i in itens:
        if "pausa" in i:
            achadas.add(10)
        if "seta" in i:
            achadas.add(11)
        if "t" not in i:
            continue
        if i.get("fraca"):
            achadas.update((4, 9))
        if i.get("forte"):
            achadas.add(8)
        if "elo" in i:
            achadas.add(6 if len(i["elo"]) > 1 else 2)
        tipos = {p[0] for p in i["p"]}
        if "some" in tipos:
            achadas.add(3)
        if tipos & {"flap", "trava"}:
            achadas.add(5)
        if "tonica" in tipos:
            achadas.add(7)
    return achadas
