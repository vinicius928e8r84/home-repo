import json
import os
import re
import subprocess
from pathlib import Path

from scripts.freios.contexto import RAIZ_PADRAO

VARIAVEL = "FABRICA_LISTA_LOCAL"
ROTULO = "<repo privado>"


def raiz_do_estado():
    feito = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=RAIZ_PADRAO,
                           capture_output=True, text=True, check=False)
    return Path(feito.stdout.strip()).parent if feito.returncode == 0 and feito.stdout.strip() else RAIZ_PADRAO


def caminho():
    return Path(os.environ.get(VARIAVEL) or raiz_do_estado() / "state/fabrica/lista-local.json")


def ler():
    if not caminho().exists():
        return {"repos": {}}
    return json.loads(caminho().read_text(encoding="utf-8"))


def achar(repos, slug):
    return next((dados for nome, dados in repos.items() if nome.lower() == slug.lower()), None)


def esconder(texto, slug):
    nomes = sorted({slug, slug.split("/")[-1]}, key=len, reverse=True)
    return re.sub("|".join(re.escape(n) for n in nomes), ROTULO, texto, flags=re.IGNORECASE)


class Mascarada:
    def __init__(self, saida, slug):
        self.saida = saida
        self.slug = slug

    def write(self, texto):
        return self.saida.write(esconder(texto, self.slug))
