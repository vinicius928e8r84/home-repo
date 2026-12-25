import base64
import html
import json
import re
import time
import urllib.error
import urllib.request
from datetime import UTC
from urllib.parse import urlencode

from scripts.posts_x import conta, texto
from scripts.posts_x.caminho import Duvida, NaoPublicou, eh_video

API = "https://api.x.com/2"
PEDACO = 4 * 1024 * 1024
CONSULTAS_DO_VIDEO = 30
MAIOR_PAUSA = 20
MENCOES_NO_COMECO = re.compile(r"^(?:@\w+\s+)+")


class Api:
    nome = "api"

    def __init__(self, entrar=conta.entrar, base=API, parar=lambda: False):
        self.entrar = entrar
        self.base = base
        self.parar = parar

    def _chamar(self, rota, cabecalhos, corpo=None):
        dados = corpo if corpo is None or isinstance(corpo, bytes) else json.dumps(corpo).encode()
        cabecalhos = {**cabecalhos, "Content-Type": "application/json", "User-Agent": "posts_x"}
        with urllib.request.urlopen(urllib.request.Request(self.base + rota, dados, cabecalhos), timeout=60) as resposta:
            return json.load(resposta)

    def _subir(self, imagem, cabecalhos):
        corpo = {"media": base64.b64encode(imagem).decode(), "media_category": "tweet_image"}
        return str(self._chamar("/media/upload", cabecalhos, corpo)["data"]["id"])

    def _subir_video(self, video, cabecalhos):
        corpo = {"media_type": "video/mp4", "total_bytes": len(video), "media_category": "tweet_video"}
        numero = str(self._chamar("/media/upload/initialize", cabecalhos, corpo)["data"]["id"])
        for indice, inicio in enumerate(range(0, len(video), PEDACO)):
            pedaco = base64.b64encode(video[inicio : inicio + PEDACO]).decode()
            corpo = {"media": pedaco, "segment_index": indice}
            self._chamar(f"/media/upload/{numero}/append", cabecalhos, corpo)
        self._esperar(numero, self._chamar(f"/media/upload/{numero}/finalize", cabecalhos, b""), cabecalhos)
        return numero

    def _esperar(self, numero, resposta, cabecalhos):
        consulta = urlencode({"command": "STATUS", "media_id": numero})
        for _ in range(CONSULTAS_DO_VIDEO):
            andamento = resposta["data"].get("processing_info")
            if not andamento or andamento["state"] == "succeeded":
                return
            if andamento["state"] == "failed":
                raise NaoPublicou("o X não conseguiu processar o vídeo")
            time.sleep(min(andamento.get("check_after_secs", 5), MAIOR_PAUSA))
            resposta = self._chamar(f"/media/upload?{consulta}", cabecalhos)
        raise NaoPublicou("o vídeo não ficou pronto no X a tempo")

    def subir(self, anexo):
        try:
            numero = (self._subir_video if eh_video(anexo) else self._subir)(anexo, self.entrar()[1])
        except NaoPublicou:
            raise
        except Exception as erro:
            raise _antes_de_publicar(erro) from None
        if self.parar():
            raise NaoPublicou("botão de parar")
        return numero

    def publicar(self, parte, midia=None, resposta_a=None):
        corpo = {"text": parte}
        if resposta_a:
            corpo["reply"] = {"in_reply_to_tweet_id": resposta_a}
        if midia:
            corpo["media"] = {"media_ids": [midia]}
        try:
            cabecalhos = self.entrar()[1]
        except Exception as erro:
            raise _antes_de_publicar(erro) from None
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

    def ler_desde(self, desde, pagina=None):
        usuario, cabecalhos = self.entrar()
        consulta = {"start_time": f"{desde.astimezone(UTC):%Y-%m-%dT%H:%M:%SZ}", "max_results": 100, "exclude": "retweets"}
        consulta |= {"tweet.fields": "created_at,referenced_tweets,attachments", "expansions": "attachments.media_keys"}
        consulta["media.fields"] = "type,width,height"
        if pagina:
            consulta["pagination_token"] = pagina
        resposta = self._chamar(f"/users/{usuario}/tweets?{urlencode(consulta)}", cabecalhos)
        itens = resposta.get("data", [])
        if resposta.get("errors"):
            incompleta = Duvida("a leitura da conta veio incompleta")
            incompleta.lidos = [str(item["id"]) for item in itens]
            raise incompleta
        midias = {midia["media_key"]: midia for midia in resposta.get("includes", {}).get("media", [])}
        return itens, midias, resposta.get("meta", {}).get("next_token")


def _antes_de_publicar(erro):
    return NaoPublicou(f"parou antes de publicar: {_resumo(erro)}")


def _resumo(erro):
    return f"o X respondeu {erro.code}" if isinstance(erro, urllib.error.HTTPError) else type(erro).__name__
