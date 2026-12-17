import json
import os

CAMINHO = os.path.join(os.path.dirname(__file__), "limiares.json")
JEITOS = ("neutra", "enfatica", "emotiva")


def carregar(caminho=CAMINHO):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


LIMIARES = carregar()
