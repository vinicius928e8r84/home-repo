import functools
import json
from typing import NamedTuple

from scripts.posts_x.caminho import Duvida, NaoPublicou
from scripts.video.publicar import acesso, envio
from scripts.video.publicar import pacote as pacotes
from scripts.video.publicar.api import DADOS, Api, ErroDeEnvio, FalhaPassageira, Pedido

CANAL = "UCvLNJXdOeFK4MWFheEpw2Ug"
PUBLICO = "public"
GUARDAR_DO_STATUS = ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")


class ApiDaFila(Api):
    antes_de_publicar = None

    def com_token(self, pedido, renovar):
        if (pedido.metodo, pedido.url) != ("PUT", self.endereco_do_status()):
            return super().com_token(pedido, renovar)
        self.credencial.token(renovar)
        self.antes_de_publicar()
        return super().com_token(pedido, False)

    def conferir_destino(self, metodo, url):
        if (metodo, url) != ("PUT", self.endereco_do_status()):
            super().conferir_destino(metodo, url)

    def endereco_do_status(self):
        return self.endereco(DADOS + "videos", part="status")


class Corte(NamedTuple):
    video: object
    dados: dict
    texto: str

    def arquivo(self, _campo):
        return self.video

    def descricao(self):
        return self.texto


def _com_nossos_erros(funcao):
    @functools.wraps(funcao)
    def dentro(*dados):
        try:
            return funcao(*dados)
        except FalhaPassageira as erro:
            raise Duvida(str(erro)) from erro
        except ErroDeEnvio as erro:
            raise NaoPublicou(str(erro)) from erro

    return dentro


class YouTube:
    nome = "youtube"

    def __init__(self, api=None, canal=CANAL, diarios=acesso.PASTA):
        self.api, self.conta, self.diarios = api or ApiDaFila(acesso.Credencial()), canal, diarios

    @_com_nossos_erros
    def subir(self, post, arquivo):
        if post.get("pacote"):
            return self._subir_pacote(pacotes.com_par(pacotes.ler(arquivo), post.get("escolha", {}).get("par", 0)))
        corte = Corte(arquivo, {"titulo": post["titulo"], "canal": self.conta}, post["partes"][0].strip())
        with envio.abrir_diario(self.diarios, corte) as diario:
            canal = envio.conferir_canal(self.api, corte)
            if not diario.dados.get("video"):
                envio.subir_video(self.api, corte, diario, canal)
            return diario.dados["video"]

    def _subir_pacote(self, pacote):
        if pacote.dados["canal"] != self.conta:
            raise ErroDeEnvio("o pacote é de outro canal")
        link, erros, espera = envio.enviar(self.api, pacote, self.diarios)
        if erros:
            raise ErroDeEnvio("; ".join(erros))
        if espera:
            raise FalhaPassageira("; ".join(espera))
        return link.removeprefix(envio.LINK)

    def _status(self, video):
        itens = self.api.ler("videos", part="status", id=video)
        if len(itens) != 1:
            raise ErroDeEnvio("o vídeo não aparece mais no canal")
        return itens[0]["status"]

    @_com_nossos_erros
    def achar(self, post):
        return post["midia"] if self._status(post["midia"])["privacyStatus"] == PUBLICO else None

    @_com_nossos_erros
    def publicar(self, post, conferir):
        video, self.api.antes_de_publicar = post["midia"], conferir
        status = {campo: valor for campo, valor in self._status(video).items() if campo in GUARDAR_DO_STATUS}
        corpo = json.dumps({"id": video, "status": status | {"privacyStatus": PUBLICO}}).encode()
        pedido = Pedido("PUT", self.api.endereco_do_status(), corpo, (("Content-Type", envio.JSON_UTF8),))
        resposta = self.api.insistir(lambda: self.api.pedir(pedido))
        if resposta.codigo != 200:
            raise ErroDeEnvio(f"o YouTube não deixou público: {resposta.motivo()}")
        return video

    @_com_nossos_erros
    def conferir(self, post):
        status = self._status(post["numero"])
        if status.get("uploadStatus") in ("failed", "rejected", "deleted"):
            return "falhou", f"o YouTube recusou: {status.get('failureReason') or status.get('rejectionReason')}"
        if status["privacyStatus"] == PUBLICO and status.get("uploadStatus") == "processed":
            return "no_ar", envio.LINK + post["numero"]
        return "espera", f"está {status['privacyStatus']} e {status.get('uploadStatus')}"

    @_com_nossos_erros
    def acesso(self, _agora):
        canal = envio.ler_canal(self.api)
        return "" if canal["id"] == self.conta else "a conta que entrou é de outro canal"
