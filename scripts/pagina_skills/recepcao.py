import contextlib
import logging
import sqlite3
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from .guarda import Guarda
from .inscricao import Inscricao, limpar_email, limpar_origem
from .lista import EmailRecusadoError, Lista, ListaForaError, ListaParadaError

registro = logging.getLogger("pagina_skills")

ARMADILHA = "contact_window"
TENTATIVAS = 10
JANELA_S = 3600
LOTE = 50


class Limite:
    def __init__(self, relogio: Callable[[], float] = time.monotonic):
        self.relogio = relogio
        self.visitas: dict[str, deque[float]] = defaultdict(deque)
        self._trava = threading.Lock()

    def deixa(self, visitante: str) -> bool:
        with self._trava:
            corte = self.relogio() - JANELA_S
            for quem in [q for q, vezes in self.visitas.items() if vezes[-1] <= corte]:
                del self.visitas[quem]
            vezes = self.visitas[visitante]
            while vezes and vezes[0] <= corte:
                vezes.popleft()
            if len(vezes) >= TENTATIVAS:
                return False
            vezes.append(self.relogio())
            return True


def entrega(pagina: dict) -> dict:
    repositorio, skills = pagina["repositorio"], pagina["skills"]
    base = f"https://github.com/{repositorio}/tree/{pagina['ramo']}/{pagina['pasta']}"
    escolhas = " ".join(f"--skill {skill}" for skill in skills)
    return {
        "command": f"npx skills add {repositorio} {escolhas}",
        "links": [{"name": skill, "url": f"{base}/{skill}"} for skill in skills],
    }


class Recepcao:
    def __init__(self, catalogo: dict, guarda: Guarda, lista: Lista, limite: Limite):
        self.catalogo = catalogo
        self.guarda = guarda
        self.lista = lista
        self.limite = limite
        self.novidade = threading.Event()
        self.parar = threading.Event()
        self.falhou = False

    def receber(self, dados: dict, visitante: str) -> tuple[int, dict]:
        pagina = dados.get("page")
        if not isinstance(pagina, str) or pagina not in self.catalogo:
            return 404, {"error": "page"}
        if dados.get(ARMADILHA):
            return 400, {"error": "trap"}
        email = limpar_email(dados.get("email"))
        if email is None:
            return 400, {"error": "email"}
        if not self.limite.deixa(visitante):
            return 429, {"error": "limit"}
        inscricao = Inscricao(email, pagina, limpar_origem(dados.get("from")))
        try:
            self.guarda.registrar(inscricao)
        except sqlite3.Error as erro:
            registro.error("nao gravou: %s", type(erro).__name__)
            return 500, {"error": "save"}
        self.novidade.set()
        return 200, entrega(self.catalogo[pagina])

    def enviar(self, inscricao: Inscricao) -> bool:
        try:
            self.lista.adicionar(inscricao)
        except EmailRecusadoError:
            registro.warning("a lista recusou um email; ele saiu da espera")
            self.guarda.apagar(inscricao)
            return False
        except ListaForaError as erro:
            registro.warning("lista fora, email na espera: %s", type(erro).__name__)
            self.falhou = True
            if isinstance(erro, ListaParadaError):
                raise
            return False
        self.guarda.marcar_enviada(inscricao)
        return True

    def reenviar(self) -> int:
        entraram, self.falhou = 0, False
        with contextlib.suppress(ListaParadaError):
            for inscricao in self.guarda.na_espera(LOTE):
                if self.parar.is_set():
                    break
                entraram += self.enviar(inscricao)
                self.parar.wait(self.lista.ritmo_s)
        return entraram
