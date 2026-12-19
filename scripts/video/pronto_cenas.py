import json

from scripts.video import roteiro_cenas, voz_marcas
from scripts.video.voz_texto import Achado

REGRA = "cenas-batem"
SEM_GRAVAR = 0


def intervalo(texto):
    cenas = set()
    for parte in texto.split(","):
        inicio, _, fim = parte.strip().partition("-")
        cenas.update(range(int(inicio), int(fim or inicio) + 1))
    return cenas



def do_roteiro_ou_mapa(dados):
    return {c.numero for c in roteiro_cenas.das_cenas(dados) if c.numero != SEM_GRAVAR}


def do_treino(dados):
    return {int(c["cena"]) for c in dados.get("cenas", [])}


def da_prosodia(mapa, entradas):
    com_marca = {voz_marcas.chave(e["frase"]) for e in entradas if isinstance(e, dict) and isinstance(e.get("frase"), str)}
    completas = set()
    for cena in roteiro_cenas.do_mapa(mapa):
        frases = [f for ponto in cena.pontos for f in ponto.frases]
        if cena.numero != SEM_GRAVAR and all(voz_marcas.chave(f) in com_marca for f in frases):
            completas.add(cena.numero)
    return completas


def ler(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def conferir(esperadas, fontes, iguais=()):
    achados = []
    for nome, cenas in fontes.items():
        for cena in sorted(esperadas - cenas):
            achados.append(Achado(f"c{cena}", REGRA, f"falta a cena {cena} em: {nome}"))
        if nome in iguais:
            for cena in sorted(cenas - esperadas):
                achados.append(Achado(f"c{cena}", REGRA, f"sobra a cena {cena} em: {nome}, que não tem no mapa de fala"))
    return achados
