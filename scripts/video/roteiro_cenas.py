import json
import re
from typing import NamedTuple

from scripts.video.prototipo_kit import marcas

SEPARADOR_DE_FRASE = re.compile(r"(?<=[.?!])\s+(?=[\"'(]?[A-Z0-9])")


class Ponto(NamedTuple):
    onde: str
    frases: tuple
    ids: tuple = ()
    meta: tuple = ()


class Cena(NamedTuple):
    numero: int
    nome: str
    fecho: bool
    pontos: tuple
    meta: tuple = ()


def frases_do_texto(texto):
    return tuple(f.strip() for f in SEPARADOR_DE_FRASE.split(texto.strip()) if f.strip())


def e_fecho(nome, marca):
    return marca is True or nome.lower().startswith("recap")


def do_roteiro(dados):
    cenas = []
    for chave in sorted(dados["cenas"], key=int):
        cena = dados["cenas"][chave]
        pontos = [Ponto(f"c{chave}-p{n}", frases_do_texto(f["texto"])) for n, f in enumerate(cena["falas"], 1)]
        if cena.get("ponte"):
            pontos.append(Ponto(f"c{chave}-ponte", frases_do_texto(cena["ponte"])))
        cenas.append(Cena(int(chave), cena["nome"], e_fecho(cena["nome"], cena.get("fecho")), tuple(pontos)))
    return cenas


def do_mapa(dados):
    cenas = []
    for cena in dados:
        pontos = []
        for n, ponto in enumerate(cena["pontos"], 1):
            frases = list(ponto["modelo"]) + ([ponto["ponte"]] if ponto.get("ponte") else [])
            pontos.append(Ponto(f"c{cena['cena']}-p{n}", tuple(frases)))
        titulo = cena.get("titulo") or ""
        cenas.append(Cena(cena["cena"], titulo, e_fecho(titulo, cena.get("fecho")), tuple(pontos)))
    return cenas


def e_roteiro(dados):
    return isinstance(dados, dict) and isinstance(dados.get("cenas"), dict)


def e_kit(dados):
    return isinstance(dados, dict) and isinstance(dados.get("pontos"), list) and "cena" in dados


def do_kit(dados):
    pontos = []
    for ponto in dados["pontos"]:
        textos = tuple(marcas.simples(f["linhas"]) for f in ponto["frases"])
        meta = tuple(ponto.get(chave, "") for chave in ("titulo", "ideia", "faz", "mostra"))
        pontos.append(Ponto(ponto["id"], textos, tuple(f["id"] for f in ponto["frases"]), meta))
    recap = any(k["texto"].lower().startswith("recap") for k in dados.get("cobrir", []))
    return [Cena(int(dados["cena"]), dados.get("tela", ""), recap, tuple(pontos), (dados.get("tela", ""),))]


def das_cenas(dados):
    if e_kit(dados):
        return do_kit(dados)
    return do_roteiro(dados) if e_roteiro(dados) else do_mapa(dados)


def ler(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return das_cenas(json.load(arquivo))


def frases_de(cenas):
    return [(ponto.ids[n] if ponto.ids else ponto.onde, frase) for cena in cenas for ponto in cena.pontos for n, frase in enumerate(ponto.frases)]
