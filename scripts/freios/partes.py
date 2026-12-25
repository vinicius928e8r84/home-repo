import os
import re
import sys
import unittest
from collections import defaultdict

from scripts.freios.contexto import carregar_json
from scripts.freios.rapidos import segundos

SEGUNDOS_POR_TESTE = 0.2


def achatar(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from achatar(item)
        else:
            yield item


def modulo(teste):
    return type(teste).__module__


def pesos(testes, medidas):
    por_modulo = defaultdict(float)
    for teste in testes:
        por_modulo[modulo(teste)] += SEGUNDOS_POR_TESTE
    return {nome: segundos(medidas, nome) if nome in medidas["modulos"] else estimado for nome, estimado in por_modulo.items()}


def dividir(por_modulo, quantas):
    cargas, donos = [0.0] * quantas, {}
    for nome in sorted(por_modulo, key=lambda n: (-por_modulo[n], n)):
        menor = cargas.index(min(cargas))
        donos[nome] = menor
        cargas[menor] += por_modulo[nome]
    return donos


def da_parte(testes, medidas, qual, quantas):
    donos = dividir(pesos(testes, medidas), quantas)
    return [teste for teste in testes if donos[modulo(teste)] == qual - 1]


def pedida(texto):
    achado = re.fullmatch(r"([1-9]\d*)/([1-9]\d*)", texto)
    if not achado or int(achado[1]) > int(achado[2]):
        raise ValueError(f"PARTE={texto!r}: use qual/quantas, por exemplo PARTE=2/4 python -m unittest scripts.freios.partes")
    return int(achado[1]), int(achado[2])


def load_tests(_carregador, _testes, _padrao):
    qual, quantas = pedida(os.environ.get("PARTE", ""))
    carregador = unittest.TestLoader()
    testes = list(achatar(carregador.discover(".")))
    if carregador.errors:
        raise ImportError(f"{len(carregador.errors)} módulo(s) de teste não carregaram, então a divisão não vale:\n" + "\n".join(carregador.errors))
    meus = da_parte(testes, carregar_json("rapidos.json"), qual, quantas)
    if not meus:
        raise ValueError(f"a parte {qual} de {quantas} ficou sem nenhum teste")
    sys.stderr.write(f"parte {qual} de {quantas}: {len(meus)} dos {len(testes)} testes\n")
    return unittest.TestSuite(meus)
