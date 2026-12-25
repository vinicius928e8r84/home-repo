import json
import urllib.error
import urllib.request
from urllib.parse import urlencode

from .inscricao import Inscricao
from .lista import EmailRecusadoError, ListaForaError, ListaParadaError

API = "https://api.kit.com"
ESPERA_S = 6
EMAIL_RUIM = b"Email address is invalid"
CORPO_MAXIMO = 4000
LIMITE_DO_KIT = 429


class SemDesvio(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


class ListaKit:
    ritmo_s = 1.1

    def __init__(self, chave: str, formulario: int, endereco: str, api: str = API):
        self.chave = chave
        self.formulario = formulario
        self.endereco = endereco.rstrip("/")
        self.api = api.rstrip("/")
        self._rede = urllib.request.build_opener(SemDesvio)

    def adicionar(self, inscricao: Inscricao) -> None:
        pessoa = {"email_address": inscricao.email}
        self._mandar("/v4/subscribers", {**pessoa, "state": "inactive"})
        origem = urlencode({"utm_source": inscricao.origem})
        veio_de = {"referrer": f"{self.endereco}/{inscricao.pagina}?{origem}"}
        self._mandar(f"/v4/forms/{self.formulario}/subscribers", pessoa | veio_de)

    def _mandar(self, rota: str, corpo: dict) -> None:
        cabecalhos = {"Content-Type": "application/json", "X-Kit-Api-Key": self.chave}
        pedido = urllib.request.Request(self.api + rota, json.dumps(corpo).encode(), cabecalhos)
        try:
            self._rede.open(pedido, timeout=ESPERA_S).close()
        except urllib.error.HTTPError as erro:
            with erro:
                if erro.code == 422 and EMAIL_RUIM in erro.read(CORPO_MAXIMO):
                    raise EmailRecusadoError from None
                parada = erro.code == LIMITE_DO_KIT
                raise (ListaParadaError if parada else ListaForaError)(f"http {erro.code}") from None
        except OSError as erro:
            raise ListaParadaError(type(erro).__name__) from None
