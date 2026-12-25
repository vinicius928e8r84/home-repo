from collections.abc import Callable, Mapping
from pathlib import Path

from .ajustes import guardar_ajustes, ler_ajustes
from .inscricao import Inscricao
from .kit import API, ListaKit
from .kit_conta import ChaveRecusadaError, KitForaError, achar_formulario
from .lista import Lista, ListaFalsa, ListaParadaError

AJUSTES = ("KIT_API_KEY", "KIT_FORM_ID", "PAGINA_ENDERECO")


def procurar_formulario(pasta: Path, api: str) -> None:
    ajustes = ler_ajustes(pasta)
    if ajustes.get("KIT_API_KEY") and not ajustes.get("KIT_FORM_ID"):
        formulario = achar_formulario(ajustes["KIT_API_KEY"], api)
        guardar_ajustes(pasta, {"KIT_FORM_ID": str(formulario or "")})


class ListaDosAjustes:
    ritmo_s = ListaKit.ritmo_s

    def __init__(self, pasta: Path, api: str = API, procurar: Callable = procurar_formulario):
        self.pasta, self.api, self.procurar = pasta, api, procurar

    def adicionar(self, inscricao: Inscricao) -> None:
        try:
            self.procurar(self.pasta, self.api)
        except (ChaveRecusadaError, KitForaError):
            raise ListaParadaError("o Kit nao confirmou a chave") from None
        ajustes = ler_ajustes(self.pasta)
        if faltam := [nome for nome in AJUSTES if not ajustes.get(nome)]:
            raise ListaParadaError(f"falta {', '.join(faltam)}")
        chave, formulario, endereco = (ajustes[nome] for nome in AJUSTES)
        ListaKit(chave, int(formulario), endereco, self.api).adicionar(inscricao)


def criar_lista(pasta: Path, ambiente: Mapping[str, str], *, falsa: bool) -> Lista:
    return ListaFalsa(pasta) if falsa else ListaDosAjustes(pasta, ambiente.get("KIT_API_URL") or API)
