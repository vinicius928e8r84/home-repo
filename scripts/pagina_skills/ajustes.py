import json
import os
from collections.abc import Mapping
from pathlib import Path

ARQUIVO = "ajustes.json"


def ler_ajustes(pasta: Path) -> dict[str, str]:
    arquivo = pasta / ARQUIVO
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def guardar_ajustes(pasta: Path, novos: Mapping[str, str]) -> None:
    todos = ler_ajustes(pasta) | dict(novos)
    provisorio = pasta / f"{ARQUIVO}.novo"
    provisorio.unlink(missing_ok=True)
    with open(os.open(provisorio, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as saida:
        json.dump(todos, saida, indent=1)
    provisorio.replace(pasta / ARQUIVO)
