import os
import subprocess
from pathlib import Path

PASTA = ".githooks"
AVISO = (
    "os ganchos do git estão desligados neste clone, então commit e push passam sem os freios; "
    "ligue com git config core.hooksPath .githooks"
)


def desligados(raiz):
    if os.environ.get("CI") or not (Path(raiz) / PASTA / "pre-commit").is_file():
        return False
    resposta = subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=raiz, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", check=False)
    return resposta.stdout.strip() != PASTA
