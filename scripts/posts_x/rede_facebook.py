import json
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from scripts.posts_x.caminho import Duvida, NaoPublicou
from scripts.video.publicar.acesso import ler_segredo
from scripts.video.publicar.api import PASSAGEIROS, ErroDeEnvio, FalhaPassageira, Pedido, trocar

GRAFO = "https://graph.facebook.com/v27.0"
SUBIDA = "https://rupload.facebook.com"
SEGREDO = Path.home() / ".config" / "facebook-pagina" / "pagina.json"
JSON = (("Content-Type", "application/json"),)
CODIGOS_PASSAGEIROS = (1, 2, 4, 17, 32, 341)
TENTATIVAS = 3
VIDEO_PARADO = ("ready", "error", "expired")
AVISAR_ANTES = timedelta(days=10)


def _ler_resposta(resposta):
    try:
        dados = json.loads(resposta.corpo or b"{}")
    except ValueError:
        dados = {}
    dados = dados if isinstance(dados, dict) else {}
    erro = dados.get("error") or {}
    if resposta.codigo in PASSAGEIROS or erro.get("code") in CODIGOS_PASSAGEIROS:
        raise Duvida(f"o Facebook respondeu {resposta.codigo} (código {erro.get('code')})")
    if resposta.codigo != 200 or erro:
        dica = "; o acesso caiu, precisa de um token novo" if erro.get("code") == 190 else ""
        raise NaoPublicou(f"o Facebook recusou ({resposta.codigo}, código {erro.get('code')}){dica}")
    return dados


def _trocar(pedido):
    try:
        return _ler_resposta(trocar(pedido))
    except FalhaPassageira as erro:
        raise Duvida(str(erro)) from erro


class Facebook:
    nome = "facebook"

    def __init__(self, segredo=SEGREDO, grafo=GRAFO, subida=SUBIDA):
        self.segredo, self.grafo, self.subida = segredo, grafo, subida

    def _dados(self):
        try:
            dados = ler_segredo(self.segredo, "falta o acesso da Página do Facebook")
        except ErroDeEnvio as erro:
            raise NaoPublicou(str(erro)) from erro
        if not str(dados.get("pagina", "")).isdigit() or not dados.get("token"):
            raise NaoPublicou("o acesso do Facebook precisa de pagina e token")
        return dados

    @property
    def conta(self):
        return str(self._dados()["pagina"])

    def _reels(self, **campos):
        dados = self._dados()
        corpo = json.dumps(campos | {"access_token": dados["token"]}, ensure_ascii=False).encode()
        return _trocar(Pedido("POST", f"{self.grafo}/{dados['pagina']}/video_reels", corpo, JSON))

    def _ler(self, alvo, campos):
        consulta = urlencode({"fields": campos, "access_token": self._dados()["token"]})
        return _trocar(Pedido("GET", f"{self.grafo}/{quote(str(alvo), safe='')}?{consulta}"))

    def _status(self, video):
        return self._ler(video, "status").get("status") or {}

    def subir(self, post, arquivo):
        aberto = self._reels(upload_phase="start")
        video, onde = str(aberto.get("video_id") or ""), str(aberto.get("upload_url") or "")
        partes, certo = urlsplit(onde), urlsplit(self.subida)
        if not video or (partes.scheme, partes.netloc) != (certo.scheme, certo.netloc):
            raise NaoPublicou("o Facebook abriu a subida num endereço que não conheço")
        dados, posicao = arquivo.read_bytes(), 0
        for tentativa in range(TENTATIVAS):
            try:
                self._mandar(onde, dados, posicao)
                return video
            except Duvida:
                if tentativa == TENTATIVAS - 1:
                    raise
                posicao = int((self._status(video).get("uploading_phase") or {}).get("bytes_transfered") or 0)
        return video

    def _mandar(self, onde, dados, posicao):
        cabecalhos = {"Authorization": f"OAuth {self._dados()['token']}", "offset": str(posicao), "file_size": str(len(dados))}
        cabecalhos["Content-Type"] = "application/octet-stream"
        if _trocar(Pedido("POST", onde, dados[posicao:], tuple(cabecalhos.items()))).get("success") is not True:
            raise NaoPublicou("o Facebook não confirmou a subida do vídeo")

    def achar(self, post):
        status = self._status(post["midia"])
        fase = (status.get("publishing_phase") or {}).get("status")
        if post["estado"] == "duvida" and (not fase or fase == "not_started" and status.get("video_status") not in VIDEO_PARADO):
            raise Duvida("o Facebook ainda não disse se publicou")
        return None if fase in (None, "not_started") else post["midia"]

    def publicar(self, post, conferir):
        conferir()
        feito = self._reels(video_id=post["midia"], upload_phase="finish", video_state="PUBLISHED", description=post["partes"][0])
        if feito.get("success") is not True:
            raise Duvida("o Facebook não confirmou o pedido de publicar")
        return post["midia"]

    def conferir(self, post):
        status = self._status(post["numero"])
        fases = [status.get(f"{fase}_phase") or {} for fase in ("uploading", "processing", "publishing")]
        erro = next((fase["error"] for fase in fases if fase.get("error")), None)
        if erro or status.get("video_status") == "error":
            return "falhou", f"o Facebook recusou o vídeo: {(erro or {}).get('message', 'sem motivo')}"[:200]
        if fases[2].get("status") == "complete":
            return "no_ar", f"https://www.facebook.com/reel/{post['numero']}"
        return "espera", f"publicação {fases[2].get('status')}"

    def acesso(self, agora):
        dados = self._dados()
        self._ler(dados["pagina"], "id")
        vence = dados.get("vence_em")
        if vence and date.fromisoformat(vence) - agora.date() <= AVISAR_ANTES:
            return f"o acesso vence em {vence}"
        return ""
