import json
import os
import re
from pathlib import Path

from scripts.freios.contexto import RAIZ_PADRAO

CAMINHO = RAIZ_PADRAO / "state/fabrica/lista-local.json"
VARIAVEL = "FABRICA_LISTA_LOCAL"
ROTULO = "<repo privado>"


def ler():
    caminho = Path(os.environ.get(VARIAVEL) or CAMINHO)
    if not caminho.exists():
        return {"repos": {}}
    return json.loads(caminho.read_text(encoding="utf-8"))


def esconder(texto, slug):
    nomes = sorted({slug, slug.split("/")[-1]}, key=len, reverse=True)
    return re.sub("|".join(re.escape(n) for n in nomes), ROTULO, texto, flags=re.IGNORECASE)


class Mascarada:
    def __init__(self, saida, slug):
        self.saida = saida
        self.slug = slug

    def write(self, texto):
        return self.saida.write(esconder(texto, self.slug))
