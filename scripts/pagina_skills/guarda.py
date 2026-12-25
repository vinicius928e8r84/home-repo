import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from .inscricao import Inscricao

TABELA = """CREATE TABLE IF NOT EXISTS inscricoes (
    email TEXT NOT NULL, pagina TEXT NOT NULL, origem TEXT NOT NULL,
    criada_em TEXT NOT NULL, enviada_em TEXT,
    PRIMARY KEY (email, pagina, origem))"""


def agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def preparar_pasta(pasta: Path) -> Path:
    pasta = pasta.expanduser().resolve()
    if any((acima / ".git").exists() for acima in (pasta, *pasta.parents)):
        raise ValueError(f"{pasta} fica dentro de um repo; os emails não podem ir para o Git")
    pasta.mkdir(parents=True, exist_ok=True)
    pasta.chmod(0o700)
    return pasta


class Guarda:
    def __init__(self, pasta: Path, nome: str = "kit.db"):
        self.arquivo = pasta / nome
        os.close(os.open(self.arquivo, os.O_CREAT | os.O_RDWR, 0o600))
        with closing(self._abrir()) as banco, banco:
            banco.execute(TABELA)

    def _abrir(self) -> sqlite3.Connection:
        return sqlite3.connect(self.arquivo, timeout=5)

    def registrar(self, inscricao: Inscricao) -> None:
        chave = (inscricao.email, inscricao.pagina, inscricao.origem)
        with closing(self._abrir()) as banco, banco:
            banco.execute(
                "INSERT OR IGNORE INTO inscricoes VALUES (?, ?, ?, ?, NULL)", (*chave, agora())
            )

    def marcar_enviada(self, inscricao: Inscricao) -> None:
        with closing(self._abrir()) as banco, banco:
            banco.execute(
                "UPDATE inscricoes SET enviada_em = ? WHERE email = ? AND pagina = ? AND origem = ?",
                (agora(), inscricao.email, inscricao.pagina, inscricao.origem),
            )

    def apagar(self, inscricao: Inscricao) -> None:
        with closing(self._abrir()) as banco, banco:
            banco.execute("DELETE FROM inscricoes WHERE email = ? AND enviada_em IS NULL", (inscricao.email,))

    def na_espera(self, quantas: int = -1) -> list[Inscricao]:
        with closing(self._abrir()) as banco:
            linhas = banco.execute(
                "SELECT email, pagina, origem FROM inscricoes WHERE enviada_em IS NULL ORDER BY RANDOM() LIMIT ?",
                (quantas,),
            ).fetchall()
        return [Inscricao(*linha) for linha in linhas]

    def parados_desde(self, corte: datetime) -> int:
        return self._contar("enviada_em IS NULL AND criada_em <= ?", corte)

    def novos_desde(self, corte: datetime) -> int:
        return self._contar("criada_em >= ?", corte)

    def _contar(self, condicao: str, corte: datetime) -> int:
        with closing(self._abrir()) as banco:
            consulta = f"SELECT COUNT(DISTINCT email) FROM inscricoes WHERE {condicao}"
            return banco.execute(consulta, (corte.isoformat(timespec="seconds"),)).fetchone()[0]
