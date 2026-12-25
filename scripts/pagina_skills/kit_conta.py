import json
import urllib.error
import urllib.request

from .kit import API, ESPERA_S, SemDesvio

NOME_DO_FORMULARIO = "skills"
PESSOAS = "/v4/subscribers"
SEM_EMAIL = b"{}"
FALTOU_O_EMAIL = 422
FORMULARIOS = "/v4/forms?type=embed&per_page=1000"


class ChaveRecusadaError(Exception):
    pass


class KitForaError(Exception):
    pass


def _pedir(chave: str, rota: str, api: str, corpo: bytes | None = None) -> dict | None:
    cabecalhos = {"X-Kit-Api-Key": chave, "Content-Type": "application/json"}
    pedido = urllib.request.Request(api.rstrip("/") + rota, data=corpo, headers=cabecalhos)
    try:
        with urllib.request.build_opener(SemDesvio).open(pedido, timeout=ESPERA_S) as resposta:
            return json.load(resposta)
    except urllib.error.HTTPError as erro:
        erro.close()
        if corpo == SEM_EMAIL and erro.code == FALTOU_O_EMAIL:
            return None
        if erro.code == 401:
            raise ChaveRecusadaError("O Kit não reconheceu esta chave. Copie de novo e tente outra vez.") from None
        if erro.code == 403:
            permissao = "View forms" if rota == FORMULARIOS else "Add and update subscribers"
            raise ChaveRecusadaError(f"Falta a permissão {permissao} nesta chave. Crie outra com ela.") from None
        raise KitForaError(f"http {erro.code}") from None
    except (OSError, ValueError) as erro:
        raise KitForaError(type(erro).__name__) from None


def achar_formulario(chave: str, api: str = API) -> int | None:
    if _pedir(chave, PESSOAS, api, SEM_EMAIL) is not None:
        raise KitForaError("o Kit aceitou um pedido sem email")
    formularios = _pedir(chave, FORMULARIOS, api).get("forms", [])
    numeros = [f["id"] for f in formularios if f["name"].strip().lower() == NOME_DO_FORMULARIO]
    return numeros[0] if len(numeros) == 1 else None
