import functools
import json
import os
import time
from decimal import Decimal

import cf_domain as cf
import hostinger as h

RECUSAS_CERTAS = (400, 401, 403, 422)
TENTATIVAS = 40
ESPERA = float(os.environ.get("COMPRAR_ESPERA", "3"))


def incerta(dominio):
    return """COMPRA: INCERTA. O pedido de %s foi enviado à Cloudflare e não sei se saiu. NÃO repita.
Olhe em dash.cloudflare.com, Domain Registration, e a fatura. Consulta: cf_domain.py status %s
Registro que bloqueia uma segunda compra: %s""" % (dominio, dominio, h.arquivo_da_trava(dominio))


def comprado(dominio):
    return "COMPRA: FEITA. %s está comprado na Cloudflare: não compre de novo. Rodar o mesmo comando é seguro, continua de onde parou." % dominio


@functools.lru_cache
def conta():
    return cf.account()


def registro(dominio):
    estado, dados = cf.call("GET", "/accounts/%s/registrar/registrations/%s" % (conta(), dominio))
    if estado not in (200, 404):
        h.parar(7, "a Cloudflare respondeu %s ao consultar o registro de %s" % (estado, dominio))
    return dados.get("result") if estado == 200 else None


def ja_e_nosso(dominio):
    return registro(dominio) is not None


def preco(dominio):
    estado, dados = cf.call("POST", "/accounts/%s/registrar/domain-check" % conta(), {"domains": [dominio]})
    if estado != 200:
        h.parar(7, "a Cloudflare respondeu %s ao pedido de preço: %s" % (estado, json.dumps(dados.get("errors"))))
    item = next(d for d in dados["result"]["domains"] if d["name"] == dominio)
    if not item.get("registrable") or item.get("tier") == "premium":
        h.parar(2, "não dá para registrar pela API da Cloudflare: %s" % (item.get("reason") or item.get("tier")))
    valores = item["pricing"]
    return Decimal(valores["registration_cost"]), valores["currency"], Decimal(valores["renewal_cost"])


def enviar(dominio):
    pedido = {"domain_name": dominio, "years": 1, "auto_renew": False}
    estado, dados = cf.call("POST", "/accounts/%s/registrar/registrations" % conta(), pedido)
    if estado in RECUSAS_CERTAS:
        os.unlink(h.arquivo_da_trava(dominio))
        h.parar(7, "a Cloudflare recusou a compra (%s): %s" % (estado, json.dumps(dados.get("errors"))), "COMPRA: NÃO SAIU. Nada foi cobrado. Conserte a causa acima e rode de novo.")
    if estado not in (200, 201, 202):
        h.parar(7, "a Cloudflare respondeu %s à compra" % estado)
    return dados["result"]["state"]


def esperar(dominio, situacao):
    for _ in range(TENTATIVAS):
        if situacao != "in_progress":
            break
        time.sleep(ESPERA)
        dados = cf.call("GET", "/accounts/%s/registrar/registrations/%s/registration-status" % (conta(), dominio))[1]
        situacao = (dados.get("result") or {}).get("state", "in_progress")
    if situacao != "succeeded":
        h.parar(7, "o registro na Cloudflare parou em %s" % situacao)


def comprar(dominio, valor):
    if not ja_e_nosso(dominio):
        with h.momento(h.antes, dominio):
            if preco(dominio)[0] != valor:
                h.parar(4, "o preço da Cloudflare mudou agora; rode de novo")
            h.travar(dominio, {"id": "cloudflare"})
        with h.momento(incerta, dominio):
            esperar(dominio, enviar(dominio))
    with h.momento(comprado, dominio):
        ficha = registro(dominio) or {}
        if ficha.get("auto_renew") is not False:
            h.parar(7, "a renovação automática não aparece desligada; desligue em dash.cloudflare.com")


def zona(dominio):
    for _ in range(TENTATIVAS):
        estado, dados = cf.call("GET", "/zones?name=" + dominio)
        if estado == 200 and dados.get("result"):
            return dados["result"][0]["id"]
        time.sleep(ESPERA)
    h.parar(7, "a zona de DNS de %s ainda não apareceu na Cloudflare; rode de novo" % dominio)


def apontar_nome(base, nome, ip):
    registros = cf.call("GET", "%s?name=%s" % (base, nome))[1]["result"]
    outros = [r for r in registros if r["type"] in ("AAAA", "CNAME")]
    atuais = [r for r in registros if r["type"] == "A"]
    if outros or len(atuais) > 1:
        h.parar(7, "o DNS de %s já tem registros que eu não troco sozinho: %s" % (nome, json.dumps(registros)))
    corpo = {"type": "A", "name": nome, "content": ip, "proxied": False, "ttl": 60}
    estado, dados = cf.call("PUT", "%s/%s" % (base, atuais[0]["id"]), corpo) if atuais else cf.call("POST", base, corpo)
    if not dados.get("success") or dados["result"]["content"] != ip:
        h.parar(7, "a Cloudflare não gravou o DNS de %s (%s): %s" % (nome, estado, json.dumps(dados.get("errors"))))


def apontar(dominio, ip, _novo):
    with h.momento(comprado, dominio):
        base = "/zones/%s/dns_records" % zona(dominio)
        for nome in (dominio, "www." + dominio):
            apontar_nome(base, nome, ip)
