import sys
import unittest
from collections import defaultdict

from scripts.freios import saida_utf8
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


def main(argv):
    if len(argv) != 2 or not all(a.isdigit() for a in argv) or not 1 <= int(argv[0]) <= int(argv[1]):
        print("uso: python -m scripts.freios.partes <qual> <quantas>")
        return 2
    qual, quantas = map(int, argv)
    carregador = unittest.TestLoader()
    testes = list(achatar(carregador.discover(".")))
    if carregador.errors:
        print("\n".join(carregador.errors))
        print(f"✗ {len(carregador.errors)} módulo(s) de teste não carregaram: a divisão não vale, então nenhuma parte passa")
        return 1
    meus = da_parte(testes, carregar_json("rapidos.json"), qual, quantas)
    print(f"parte {qual} de {quantas}: {len(meus)} dos {len(testes)} testes", flush=True)
    resultado = unittest.TextTestRunner().run(unittest.TestSuite(meus))
    return 0 if meus and resultado.wasSuccessful() else 1


if __name__ == "__main__":
    saida_utf8.configurar()
    sys.exit(main(sys.argv[1:]))
