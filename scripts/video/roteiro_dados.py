import json
import os

CAMINHO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roteiro-termos.json")


def carregar(caminho=CAMINHO):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


DADOS = carregar()
