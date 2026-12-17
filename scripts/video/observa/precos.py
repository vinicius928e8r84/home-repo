import json
import os

ARQUIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "precos.json")
MILHAO = 1_000_000
CAMPOS = ("entrada", "saida", "cache_lido", "cache_escrito")
FATOR_DO_CACHE = {"cache_lido": "cache_lido", "cache_escrito": "cache_escrito"}
LISTA = "lista"
DESCONHECIDO = "desconhecido"


def carregar(caminho=ARQUIVO):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def nome_do_modelo(modelo):
    return str(modelo or "").rsplit("/", 1)[-1]


def preco_do_modelo(tabela, modelo):
    nome = nome_do_modelo(modelo)
    vistos = set()
    while nome not in vistos:
        vistos.add(nome)
        preco = tabela["modelos"].get(nome)
        if not isinstance(preco, dict):
            return None
        if "igual_a" not in preco:
            return preco
        nome = preco["igual_a"]
    return None


def custo(tabela, modelo, tokens):
    preco = preco_do_modelo(tabela, modelo)
    if preco is None:
        return {"usd": None, "brl": None, "preco": DESCONHECIDO}
    total = tokens["entrada"] * preco["entrada"] + tokens["saida"] * preco["saida"]
    for campo, fator in FATOR_DO_CACHE.items():
        total += tokens[campo] * preco["entrada"] * tabela[fator]
    usd = round(total / MILHAO, 4)
    return {"usd": usd, "brl": round(usd * tabela["cambio_brl"], 4), "preco": LISTA}
