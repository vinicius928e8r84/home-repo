import http.client
import json
import time
from typing import NamedTuple
from urllib.parse import parse_qs, urlencode, urlsplit

BASE = "https://youtube.googleapis.com"
HOSTS_DO_ENVIO = ("youtube.googleapis.com", "www.googleapis.com")
DADOS = "/youtube/v3/"
SUBIDA = "/upload/youtube/v3/"
PERMITIDOS = {
    ("GET", DADOS + "channels"),
    ("GET", DADOS + "playlistItems"),
    ("GET", DADOS + "videos"),
    ("GET", DADOS + "captions"),
    ("POST", SUBIDA + "videos"),
    ("PUT", SUBIDA + "videos"),
    ("POST", SUBIDA + "captions"),
    ("POST", SUBIDA + "thumbnails/set"),
}
PASSAGEIROS = (429, 500, 502, 503, 504)
TENTATIVAS = 5
ESPERA_MAXIMA_S = 60


class ErroDeEnvio(Exception):
    pass


class FalhaPassageira(ErroDeEnvio):
    pass


class Resposta(NamedTuple):
    codigo: int
    cabecalhos: dict
    corpo: bytes

    def json(self):
        try:
            dados = json.loads(self.corpo or b"{}")
        except ValueError as erro:
            raise ErroDeEnvio(f"o YouTube respondeu {self.codigo} com um corpo que não é JSON") from erro
        if not isinstance(dados, dict):
            raise ErroDeEnvio(f"o YouTube respondeu {self.codigo} com um JSON que não é objeto")
        return dados

    def motivo(self):
        try:
            erro = json.loads(self.corpo).get("error", {})
            return f"{self.codigo} {erro['errors'][0]['reason']}: {erro.get('message', '')}"[:300]
        except (ValueError, AttributeError, KeyError, IndexError, TypeError):
            return str(self.codigo)


class Pedido(NamedTuple):
    metodo: str
    url: str
    corpo: bytes = b""
    cabecalhos: tuple = ()


def conectar(partes):
    tipo = http.client.HTTPSConnection if partes.scheme == "https" else http.client.HTTPConnection
    return tipo(partes.hostname, partes.port, timeout=120)


def trocar(pedido):
    partes = urlsplit(pedido.url)
    conexao = conectar(partes)
    try:
        alvo = partes.path + (f"?{partes.query}" if partes.query else "")
        conexao.request(pedido.metodo, alvo, body=None if pedido.metodo == "GET" else pedido.corpo, headers=dict(pedido.cabecalhos))
        r = conexao.getresponse()
        return Resposta(r.status, {k.lower(): v for k, v in r.getheaders()}, r.read())
    except (OSError, http.client.HTTPException) as erro:
        raise FalhaPassageira(f"a conexão caiu ({type(erro).__name__})") from erro
    finally:
        conexao.close()


class Api:
    def __init__(self, credencial, base=BASE, dormir=time.sleep):
        self.credencial, self.base, self.dormir = credencial, base, dormir

    def endereco(self, caminho, **consulta):
        return f"{self.base}{caminho}?{urlencode(consulta)}"

    def conferir_destino(self, metodo, url):
        partes, base = urlsplit(url), urlsplit(self.base)
        hosts = HOSTS_DO_ENVIO if self.base == BASE else (base.netloc,)
        if partes.scheme != base.scheme or partes.netloc not in hosts:
            raise ErroDeEnvio(f"endereço fora do YouTube recusado: {partes.scheme}://{partes.netloc}")
        if (metodo, partes.path) not in PERMITIDOS:
            raise ErroDeEnvio(f"o publicar não faz {metodo} {partes.path}")
        if metodo == "PUT" and not parse_qs(partes.query).get("upload_id"):
            raise ErroDeEnvio("o publicar só faz PUT numa sessão de envio, com upload_id")

    def pedir(self, pedido):
        self.conferir_destino(pedido.metodo, pedido.url)
        resposta = self.com_token(pedido, False)
        if resposta.codigo == 401:
            resposta = self.com_token(pedido, True)
        if resposta.codigo in PASSAGEIROS:
            raise FalhaPassageira(f"o YouTube respondeu {resposta.motivo()}")
        return resposta

    def com_token(self, pedido, renovar):
        token = self.credencial.token(renovar)
        cabecalhos = {**dict(pedido.cabecalhos), "Authorization": f"Bearer {token}"}
        return trocar(pedido._replace(cabecalhos=tuple(cabecalhos.items())))

    def insistir(self, acao):
        for tentativa in range(TENTATIVAS):
            try:
                return acao()
            except FalhaPassageira:
                if tentativa == TENTATIVAS - 1:
                    raise
                self.dormir(min(2 ** tentativa, ESPERA_MAXIMA_S))

    def ler(self, recurso, **consulta):
        pedido = Pedido("GET", self.endereco(DADOS + recurso, **consulta))
        resposta = self.insistir(lambda: self.pedir(pedido))
        if resposta.codigo == 404 and recurso == "playlistItems":
            return []
        if resposta.codigo != 200:
            raise ErroDeEnvio(f"não consegui ler {recurso}: {resposta.motivo()}")
        return resposta.json().get("items") or []
