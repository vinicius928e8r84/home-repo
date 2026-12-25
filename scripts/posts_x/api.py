import base64
import html
import json
import re
import urllib.error
import urllib.request
from datetime import UTC
from urllib.parse import urlencode

from scripts.posts_x import conta, texto
from scripts.posts_x.caminho import Duvida, NaoPublicou

API = "https://api.x.com/2"
MENCOES_NO_COMECO = re.compile(r"^(?:@\w+\s+)+")


class Api:
    nome = "api"

    def __init__(self, entrar=conta.entrar, base=API):
        self.entrar = entrar
        self.base = base

    def _chamar(self, rota, cabecalhos, corpo=None):
        dados = None if corpo is None else json.dumps(corpo).encode()
        cabecalhos = {**cabecalhos, "Content-Type": "application/json", "User-Agent": "posts_x"}
        with urllib.request.urlopen(urllib.request.Request(self.base + rota, dados, cabecalhos), timeout=60) as resposta:
            return json.load(resposta)

    def _subir(self, imagem, cabecalhos):
        corpo = {"media": base64.b64encode(imagem).decode(), "media_category": "tweet_image"}
        return str(self._chamar("/media/upload", cabecalhos, corpo)["data"]["id"])

    def publicar(self, parte, imagem=None, resposta_a=None):
        corpo = {"text": parte}
        if resposta_a:
            corpo["reply"] = {"in_reply_to_tweet_id": resposta_a}
        try:
            cabecalhos = self.entrar()[1]
            if imagem is not None:
                corpo["media"] = {"media_ids": [self._subir(imagem, cabecalhos)]}
        except Exception as erro:
            raise NaoPublicou(f"parou antes de publicar: {_resumo(erro)}") from None
        try:
            return str(self._chamar("/tweets", cabecalhos, corpo)["data"]["id"])
        except urllib.error.HTTPError as erro:
            if 400 <= erro.code < 500 and erro.code != 408 and b"duplicate" not in erro.read().lower():
                raise NaoPublicou(f"o X recusou com {erro.code}") from None
            raise Duvida(f"o X respondeu {erro.code}") from None
        except Exception as erro:
            raise Duvida(f"sem confirmação: {type(erro).__name__}") from None

    def procurar(self, parte, desde, respostas, pagina=None):
        usuario, cabecalhos = self.entrar()
        consulta = {"start_time": f"{desde.astimezone(UTC):%Y-%m-%dT%H:%M:%SZ}", "max_results": 100}
        consulta["exclude"] = "retweets" if respostas else "retweets,replies"
        if pagina:
            consulta["pagination_token"] = pagina
        resposta = self._chamar(f"/users/{usuario}/tweets?{urlencode(consulta)}", cabecalhos)
        lidos = [str(item["id"]) for item in resposta.get("data", [])]
        for item in resposta.get("data", []):
            dito = MENCOES_NO_COMECO.sub("", html.unescape(item["text"]))
            if texto.igual(dito) == texto.igual(parte):
                return str(item["id"]), lidos, None
        if resposta.get("errors"):
            incompleta = Duvida("a leitura da conta veio incompleta")
            incompleta.lidos = lidos
            raise incompleta
        return None, lidos, resposta.get("meta", {}).get("next_token")


def _resumo(erro):
    return f"o X respondeu {erro.code}" if isinstance(erro, urllib.error.HTTPError) else type(erro).__name__
