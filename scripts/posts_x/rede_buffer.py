import base64
import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from scripts.posts_x.caminho import Duvida, NaoPublicou, perto_de_vencer
from scripts.video.publicar.acesso import ler_segredo
from scripts.video.publicar.api import PASSAGEIROS, ErroDeEnvio, FalhaPassageira, Pedido, trocar

GRAPHQL = "https://api.buffer.com"
SUBIDA = "https://uploads.buffer.com/uploads"
SEGREDO = Path.home() / ".config" / "buffer" / "chave.json"
PEDACO = 48 * 1024 * 1024
TENTATIVAS = 3
ESPERAS_DO_VIDEO_S = (5, 10, 20, 40)
FOLGA_DO_RELOGIO = timedelta(minutes=5)
CANAIS = """query($org: OrganizationId!) { channels(input: {organizationId: $org}) {
 id name service isDisconnected isLocked isQueuePaused } }"""
VIDEOS = "query($input: AssetsInput!) { assets(input: $input) { edges { node { id status } } } }"
POSTS = """query($input: PostsInput!, $depois: String) { posts(input: $input, first: 50, after: $depois) {
 edges { node { id text status } } pageInfo { hasNextPage endCursor } } }"""
POST = "query($input: PostInput!) { post(input: $input) { id status externalLink error { message } } }"
CRIAR = """mutation($input: CreatePostInput!) { createPost(input: $input) {
 ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"""
METADADOS = {"instagram": {"instagram": {"type": "reel", "shouldShareToFeed": True}}}


class Buffer:
    def __init__(self, nome, segredo=SEGREDO, enderecos=(GRAPHQL, SUBIDA), dormir=time.sleep):
        self.nome, self.segredo, self.dormir = nome, segredo, dormir
        self.graphql, self.subida = enderecos
        self.lido = None

    def _segredo(self):
        try:
            dados = ler_segredo(self.segredo, "falta a chave da API do Buffer")
        except ErroDeEnvio as erro:
            raise NaoPublicou(str(erro)) from erro
        if not dados.get("chave"):
            raise NaoPublicou("falta a chave da API do Buffer")
        return dados

    def _trocar(self, metodo, url, corpo, **cabecalhos):
        cabecalhos = {nome.replace("_", "-"): valor for nome, valor in cabecalhos.items()} | {"Authorization": f"Bearer {self._segredo()['chave']}"}
        try:
            resposta = trocar(Pedido(metodo, url, corpo, tuple(cabecalhos.items())))
        except FalhaPassageira as erro:
            raise Duvida(str(erro)) from erro
        if resposta.codigo in PASSAGEIROS:
            raise Duvida(f"o Buffer respondeu {resposta.codigo}")
        if resposta.codigo not in (200, 201, 204):
            dica = "; a chave caiu ou não tem a permissão" if resposta.codigo in (401, 403) else ""
            raise NaoPublicou(f"o Buffer recusou ({resposta.codigo}){dica}")
        return resposta

    def _pedir(self, consulta, **variaveis):
        corpo = json.dumps({"query": consulta, "variables": variaveis}, ensure_ascii=False).encode()
        try:
            dados = self._trocar("POST", self.graphql, corpo, Content_Type="application/json").json()
        except ErroDeEnvio as erro:
            raise Duvida("o Buffer respondeu algo que não entendi") from erro
        if dados.get("errors"):
            codigo = (dados["errors"][0].get("extensions") or {}).get("code")
            recusou = codigo in ("UNAUTHORIZED", "FORBIDDEN", "NOT_FOUND")
            raise (NaoPublicou if recusou else Duvida)(f"o Buffer respondeu com erro {codigo}")
        return dados.get("data") or {}

    def _canal(self):
        if self.lido is None:
            organizacoes = self._pedir("query { account { organizations { id } } }")["account"]["organizations"]
            achados = [(o["id"], c) for o in organizacoes for c in self._pedir(CANAIS, org=o["id"])["channels"] if c["service"] == self.nome]
            if len(achados) != 1:
                raise NaoPublicou(f"esperava 1 canal de {self.nome} no Buffer e achei {len(achados)}")
            self.lido = achados[0]
        return self.lido

    @property
    def conta(self):
        return self._canal()[1]["name"]

    def _problema(self):
        canal = self._canal()[1]
        nomes = {"isDisconnected": "a ligação caiu, refaça em Channels", "isLocked": "o canal está travado", "isQueuePaused": "a fila do canal está pausada"}
        return ", ".join(aviso for campo, aviso in nomes.items() if canal[campo])

    def acesso(self, agora):
        self.lido = None
        return self._problema() or perto_de_vencer(self._segredo(), agora)

    def subir(self, _post, arquivo):
        self.lido = None
        problema = self._problema()
        if problema:
            raise NaoPublicou(problema)
        video = self._mandar_arquivo(arquivo)
        for espera in ESPERAS_DO_VIDEO_S:
            situacao = self._situacao_do_video(video)
            if situacao == "ready":
                return video
            if situacao == "failed":
                raise NaoPublicou("o Buffer não conseguiu ler o vídeo")
            self.dormir(espera)
        raise Duvida("o Buffer ainda processa o vídeo")

    def _situacao_do_video(self, video):
        achados = self._pedir(VIDEOS, input={"organizationId": self._canal()[0], "ids": [video]})["assets"]["edges"]
        return achados[0]["node"]["status"] if achados else "failed"

    def _mandar_arquivo(self, arquivo):
        campos = {"filename": arquivo.name, "organizationId": self._canal()[0]}
        ficha = ",".join(f"{nome} {base64.b64encode(valor.encode()).decode()}" for nome, valor in campos.items())
        total = arquivo.stat().st_size
        aberto = self._trocar("POST", self.subida, b"", Tus_Resumable="1.0.0", Upload_Length=str(total), Upload_Metadata=ficha, Content_Length="0")
        onde = urljoin(self.subida, aberto.cabecalhos.get("location", ""))
        if urlsplit(onde)[:2] != urlsplit(self.subida)[:2] or onde == self.subida:
            raise NaoPublicou("o Buffer abriu a subida num endereço que não conheço")
        with open(arquivo, "rb") as aberto_para_ler:
            return self._mandar_pedacos(onde, aberto_para_ler, total)

    def _mandar_pedacos(self, onde, arquivo, total):
        posicao, falhas, resposta = 0, 0, None
        while posicao < total:
            arquivo.seek(posicao)
            pedaco = arquivo.read(PEDACO)
            try:
                resposta = self._trocar(
                    "PATCH", onde, pedaco, Tus_Resumable="1.0.0", Upload_Offset=str(posicao), Content_Type="application/offset+octet-stream"
                )
            except Duvida:
                falhas, resposta = falhas + 1, None
                if falhas >= TENTATIVAS:
                    raise
                posicao = self._onde_parou(onde, posicao)
                continue
            posicao += len(pedaco)
        if resposta is None:
            raise Duvida("o Buffer recebeu o vídeo e a resposta se perdeu")
        video = json.loads(resposta.corpo or b"{}").get("id")
        if not video:
            raise NaoPublicou("o Buffer recebeu o vídeo sem dizer o id")
        return video

    def _onde_parou(self, onde, posicao):
        self.dormir(ESPERAS_DO_VIDEO_S[0])
        lido = self._trocar("HEAD", onde, b"", Tus_Resumable="1.0.0").cabecalhos.get("upload-offset")
        return int(lido) if lido and lido.isdigit() else posicao

    def achar(self, post):
        desde = (datetime.fromisoformat(post["criado_em"]) - FOLGA_DO_RELOGIO).astimezone(UTC)
        organizacao, canal = self._canal()
        filtro = {"channelIds": [canal["id"]], "createdAt": {"start": desde.strftime("%Y-%m-%dT%H:%M:%S.000Z")}}
        depois = None
        while True:
            lidos = self._pedir(POSTS, input={"organizationId": organizacao, "filter": filtro}, depois=depois)["posts"]
            for ponta in lidos["edges"] or []:
                achado = ponta["node"]
                if achado["status"] not in ("error", "draft") and achado["text"].split() == post["partes"][0].split():
                    return achado["id"]
            if not lidos["pageInfo"]["hasNextPage"]:
                return None
            depois = lidos["pageInfo"]["endCursor"]

    def publicar(self, post, conferir):
        pedido = {"channelId": self._canal()[1]["id"], "text": post["partes"][0], "schedulingType": "automatic", "mode": "shareNow"}
        pedido |= {"assets": [{"video": {"id": post["midia"]}}]}
        if self.nome in METADADOS:
            pedido["metadata"] = METADADOS[self.nome]
        conferir()
        feito = self._pedir(CRIAR, input=pedido).get("createPost") or {}
        if feito.get("post"):
            return feito["post"]["id"]
        if feito.get("message"):
            raise NaoPublicou(f"o Buffer não aceitou o post: {feito['message']}"[:300])
        raise Duvida("o Buffer respondeu sem dizer se criou o post")

    def conferir(self, post):
        lido = self._pedir(POST, input={"id": post["numero"]})["post"]
        if lido["status"] == "sent":
            return "no_ar", lido.get("externalLink") or ""
        if lido["status"] in ("error", "draft", "needs_approval"):
            return "falhou", f"o Buffer não publicou: {(lido.get('error') or {}).get('message', lido['status'])}"[:300]
        return "espera", f"no Buffer está {lido['status']}"
