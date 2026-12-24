import base64
import json
import secrets
import time
import urllib.error
import urllib.request
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode

from scripts.coletor import guarda

ARQUIVO = Path.home() / ".config/coletor-x/conta.json"
API = "https://api.x.com/2"
AUTORIZAR = "https://x.com/i/oauth2/authorize"
ESCOPOS = "tweet.read users.read offline.access"
FOLGA_DO_TOKEN = 120


class PrecisaEntrar(RuntimeError):
    pass


class Recusou(RuntimeError):
    def __init__(self, codigo):
        super().__init__(f"o X respondeu {codigo}")
        self.codigo = codigo


def http(url, dados=None, cabecalhos=None):
    corpo = urlencode(dados).encode() if dados else None
    pedido = urllib.request.Request(url, corpo, {"User-Agent": "coletor", **(cabecalhos or {})})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            return json.load(resposta)
    except urllib.error.HTTPError as erro:
        raise Recusou(erro.code) from None


def _base64_de_url(dados):
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def pedido_de_login(codigos, volta):
    verificador, estado = secrets.token_urlsafe(48), secrets.token_urlsafe(24)
    campos = {
        "response_type": "code",
        "client_id": codigos["client_id"],
        "redirect_uri": volta,
        "scope": ESCOPOS,
        "state": estado,
        "code_challenge": _base64_de_url(sha256(verificador.encode()).digest()),
        "code_challenge_method": "S256",
    }
    return f"{AUTORIZAR}?{urlencode(campos)}", {**codigos, "volta": volta, "estado": estado, "verificador": verificador}


def _pedir_token(conta, dados, chamar):
    if conta["client_secret"]:
        par = base64.b64encode(f"{conta['client_id']}:{conta['client_secret']}".encode()).decode()
        cabecalhos = {"Authorization": f"Basic {par}"}
    else:
        dados, cabecalhos = {**dados, "client_id": conta["client_id"]}, {}
    resposta = chamar(f"{API}/oauth2/token", dados, cabecalhos)
    return {
        **conta,
        "acesso": resposta["access_token"],
        "renovar": resposta["refresh_token"],
        "vence": time.time() + resposta["expires_in"],
    }


def salvar(conta, arquivo=ARQUIVO):
    guarda.trocar(arquivo, json.dumps(conta))


def concluir_login(pedido, codigo, arquivo=ARQUIVO, chamar=http):
    dados = {
        "grant_type": "authorization_code",
        "code": codigo,
        "redirect_uri": pedido["volta"],
        "code_verifier": pedido["verificador"],
    }
    conta = {nome: pedido[nome] for nome in ("client_id", "client_secret")}
    conta = _pedir_token(conta, dados, chamar)
    salvar(conta, arquivo)
    eu = chamar(f"{API}/users/me", None, {"Authorization": f"Bearer {conta['acesso']}"})["data"]
    salvar({**conta, "id": eu["id"]}, arquivo)
    return eu["username"]


def abrir(arquivo=ARQUIVO, chamar=http):
    conta = json.loads(arquivo.read_text(encoding="utf-8"))
    if "id" not in conta:
        raise PrecisaEntrar("o login do X não terminou")
    if conta["vence"] - FOLGA_DO_TOKEN < time.time():
        try:
            conta = _pedir_token(conta, {"grant_type": "refresh_token", "refresh_token": conta["renovar"]}, chamar)
        except Recusou as erro:
            if erro.codigo in (400, 401):
                raise PrecisaEntrar("o login do X venceu") from None
            raise
        salvar(conta, arquivo)
    return conta["id"], {"Authorization": f"Bearer {conta['acesso']}"}
