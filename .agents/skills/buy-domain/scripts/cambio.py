import functools
import json
import os
import urllib.request
from decimal import Decimal

import hostinger

URL = os.environ.get("CAMBIO_URL", "https://economia.awesomeapi.com.br/json/last/USD-BRL")
MARGEM = Decimal("1.10")
FAIXA = (Decimal(4), Decimal(10))


@functools.lru_cache
def dolar():
    with urllib.request.urlopen(URL, timeout=15) as resposta:
        valor = Decimal(json.load(resposta)["USDBRL"]["ask"])
    if not FAIXA[0] <= valor <= FAIXA[1]:
        hostinger.parar(7, "cotação do dólar fora do esperado: %s" % valor)
    return valor


def em_reais(valor, moeda):
    if moeda == "BRL":
        return valor
    if moeda != "USD":
        hostinger.parar(7, "não sei converter %s para reais" % moeda)
    return valor * dolar() * MARGEM
