import base64
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from scripts.video.publicar.api import PASSAGEIROS, ErroDeEnvio, FalhaPassageira, Pedido, trocar

PASTA = Path.home() / ".config" / "youtube-canal"
AUTORIZAR = "https://accounts.google.com/o/oauth2/v2/auth"
TROCAR = "https://oauth2.googleapis.com/token"
VOLTA = "http://127.0.0.1:8765/"
ESCOPO = "https://www.googleapis.com/auth/youtube.force-ssl"
FOLGA_S = 120


def gravar(caminho, dados):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisorio = caminho.with_name(caminho.name + ".novo")
    descritor = os.open(provisorio, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
        os.chmod(provisorio, 0o600)
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)
        arquivo.flush()
        os.fsync(arquivo.fileno())
    os.replace(provisorio, caminho)


def ler_segredo(caminho, falta):
    caminho = Path(caminho)
    if not caminho.is_file():
        raise ErroDeEnvio(falta)
    if caminho.stat().st_mode & 0o077:
        raise ErroDeEnvio(f"{caminho} está aberto a outros usuários; rode chmod 600 nele")
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except ValueError as erro:
        raise ErroDeEnvio(f"{caminho} não é JSON") from erro


def cliente(pasta):
    dados = ler_segredo(Path(pasta) / "cliente.json", f"falta o cliente.json do Google em {pasta}")
    instalado = dados.get("installed") or {}
    if not instalado.get("client_id") or not instalado.get("client_secret"):
        raise ErroDeEnvio("o cliente.json não é de um app de computador")
    return {"client_id": instalado["client_id"], "client_secret": instalado["client_secret"]}


def pedir_token(campos, endereco):
    cabecalhos = (("Content-Type", "application/x-www-form-urlencoded"),)
    resposta = trocar(Pedido("POST", endereco, urlencode(campos).encode(), cabecalhos))
    if resposta.codigo in PASSAGEIROS:
        raise FalhaPassageira(f"o Google respondeu {resposta.codigo} ao renovar o acesso")
    if resposta.codigo != 200:
        try:
            motivo = json.loads(resposta.corpo).get("error")
        except (ValueError, AttributeError):
            motivo = None
        dica = "; o dono precisa entrar de novo" if motivo == "invalid_grant" else ""
        raise ErroDeEnvio(f"o Google recusou o acesso ({resposta.codigo} {motivo}){dica}")
    return resposta.json()


class Credencial:
    def __init__(self, pasta=PASTA, endereco=TROCAR):
        self.pasta, self.endereco, self.atual, self.vence = Path(pasta), endereco, None, 0.0

    def token(self, renovar=False):
        if renovar or not self.atual or time.monotonic() > self.vence:
            guardado = ler_segredo(self.pasta / "acesso.json", "o dono ainda não entrou: rode publicar entrar")
            campos = {**cliente(self.pasta), "grant_type": "refresh_token", "refresh_token": guardado["refresh_token"]}
            novo = pedir_token(campos, self.endereco)
            self.atual, self.vence = novo["access_token"], time.monotonic() + int(novo.get("expires_in", 0)) - FOLGA_S
        return self.atual


def comecar(pasta=PASTA):
    dados = cliente(pasta)
    verificador, estado = secrets.token_urlsafe(64), secrets.token_urlsafe(24)
    gravar(Path(pasta) / "pendente.json", {"verificador": verificador, "estado": estado})
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    consulta = {
        "client_id": dados["client_id"], "redirect_uri": VOLTA, "response_type": "code", "scope": ESCOPO,
        "code_challenge": desafio, "code_challenge_method": "S256", "state": estado,
        "access_type": "offline", "prompt": "consent select_account",
    }
    return f"{AUTORIZAR}?{urlencode(consulta)}"


def terminar(volta, pasta=PASTA, endereco=TROCAR):
    pasta = Path(pasta)
    pendente = ler_segredo(pasta / "pendente.json", "nenhum login começado: rode publicar entrar primeiro")
    consulta = parse_qs(urlsplit(volta.strip()).query)
    if not volta.strip().startswith(VOLTA) or consulta.get("state") != [pendente["estado"]]:
        raise ErroDeEnvio("o endereço de volta não é o deste login")
    if not consulta.get("code"):
        raise ErroDeEnvio(f"o login não foi aceito: {consulta.get('error', ['sem código'])[0]}")
    campos = {
        **cliente(pasta), "grant_type": "authorization_code", "code": consulta["code"][0],
        "code_verifier": pendente["verificador"], "redirect_uri": VOLTA,
    }
    novo = pedir_token(campos, endereco)
    if not novo.get("refresh_token") or ESCOPO not in str(novo.get("scope", "")).split():
        raise ErroDeEnvio("o Google não deu o acesso pedido; entre de novo e deixe a permissão marcada")
    gravar(pasta / "acesso.json", {"refresh_token": novo["refresh_token"]})
    (pasta / "pendente.json").unlink()
