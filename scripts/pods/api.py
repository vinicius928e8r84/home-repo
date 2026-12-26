import json
import os
import re
import urllib.error
import urllib.request

BASE = "https://api.runpod.io/"
PREFIXO = "crew-noite-"
PERMITIDAS = (("GET", r"v2/pods"), ("GET", r"v2/pods/[\w-]+"), ("GET", r"v2/billing/balance"), ("GET", r"v2/catalog/cpus"),
              ("POST", r"v2/pods"), ("DELETE", r"v2/pods/[\w-]+"), ("PATCH", r"v2/pods/[\w-]+"))


class Recusado(Exception):
    def __init__(self, status, texto):
        super().__init__("a Runpod respondeu %s: %s" % (status, texto))
        self.status = status
        self.sem_estoque = status == 400 and "no longer any instances" in texto


def chave():
    with open(os.path.expanduser("~/.config/runpod.env"), encoding="utf-8") as f:
        achou = re.search(r"^(?:export\s+)?RUNPOD_API_KEY=[\"']?([^\"'\s]+)", f.read(), re.M)
    if not achou:
        raise SystemExit("falta RUNPOD_API_KEY em ~/.config/runpod.env")
    return achou.group(1)


def pedir(metodo, caminho, corpo=None, unica=None):
    if not any(metodo == m and re.fullmatch(padrao, caminho) for m, padrao in PERMITIDAS):
        raise ValueError("pedido fora da lista: %s %s" % (metodo, caminho))
    base = os.environ.get("PODS_API_FALSA")
    if base and not base.startswith("http://127.0.0.1:"):
        raise ValueError("PODS_API_FALSA só aceita 127.0.0.1")
    cabecalhos = {"Authorization": "Bearer " + ("falsa" if base else chave()), "Content-Type": "application/json", "User-Agent": "home-repo-pods"}
    if unica:
        cabecalhos["Idempotency-Key"] = unica
    dados = json.dumps(corpo).encode() if corpo is not None else None
    pedido = urllib.request.Request((base or BASE) + caminho, data=dados, headers=cabecalhos, method=metodo)
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            texto = resposta.read().decode()
    except urllib.error.HTTPError as e:
        raise Recusado(e.code, e.read().decode("utf-8", "replace")[:300]) from None
    return json.loads(texto) if texto.strip() else {}


def criar(corpo, unica):
    return pedir("POST", "v2/pods", corpo, unica)


def ler(pod):
    try:
        lido = pedir("GET", "v2/pods/" + pod)
    except Recusado as e:
        if e.status == 404:
            return None
        raise
    return None if lido.get("status") == "TERMINATED" else lido


def nossos():
    return [p for p in pedir("GET", "v2/pods")["pods"] if p.get("name", "").startswith(PREFIXO) and p.get("status") != "TERMINATED"]


def apagar(pod):
    try:
        pedir("DELETE", "v2/pods/" + pod)
    except Recusado as e:
        if e.status != 404:
            raise
    return ler(pod) is None


def adiar(pod, texto):
    pedir("PATCH", "v2/pods/" + pod, dict(stopAt=texto))
    return (ler(pod) or {}).get("stopAt")


def saldo():
    return pedir("GET", "v2/billing/balance")["balanceAmount"]


def preco(sabor, nucleos):
    lista = pedir("GET", "v2/catalog/cpus")
    lista = lista if isinstance(lista, list) else lista.get("data") or lista.get("cpus")
    return next(c["price"]["securePerVcpu"] for c in lista if c["id"] == sabor) * nucleos
