import json
import threading
from pathlib import Path
from typing import Protocol

from .inscricao import Inscricao


class ListaForaError(Exception):
    pass


class ListaParadaError(ListaForaError):
    pass


class EmailRecusadoError(Exception):
    pass


class Lista(Protocol):
    ritmo_s: float

    def adicionar(self, inscricao: Inscricao) -> None: ...


class ListaFalsa:
    ritmo_s = 0.0

    def __init__(self, pasta: Path):
        self.arquivo = pasta / "lista-falsa.json"
        self.queda = pasta / "servico-fora"
        self._trava = threading.Lock()

    def adicionar(self, inscricao: Inscricao) -> None:
        if self.queda.exists():
            raise ListaForaError
        with self._trava:
            pessoas = self.pessoas()
            origens = pessoas.setdefault(inscricao.email, [])
            origem = f"{inscricao.pagina}/{inscricao.origem}"
            if origem not in origens:
                origens.append(origem)
            novo = self.arquivo.with_suffix(".novo")
            novo.write_text(json.dumps(pessoas, indent=1), encoding="utf-8")
            novo.replace(self.arquivo)

    def pessoas(self) -> dict[str, list[str]]:
        if not self.arquivo.exists():
            return {}
        return json.loads(self.arquivo.read_text(encoding="utf-8"))
