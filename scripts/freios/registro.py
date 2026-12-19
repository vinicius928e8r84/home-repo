import hashlib
import json
import os
import tempfile
from pathlib import Path

from scripts.freios import grafo

VARIAVEL_DA_PASTA = "FREIOS_CACHE"


def pasta_padrao():
    return Path(os.environ.get(VARIAVEL_DA_PASTA) or Path.home() / ".cache" / "freios")


def _gravar_atomico(caminho, conteudo):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(dir=caminho.parent, suffix=".tmp")
    with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
        json.dump(conteudo, arquivo)
    os.replace(temporario, caminho)


class Registro:
    def __init__(self, pasta):
        self.pasta = Path(pasta)

    def _arquivo(self, modulo, impressao):
        nome = hashlib.sha256(f"{modulo}\0{impressao}".encode()).hexdigest()[:40]
        return self.pasta / "testes" / f"{nome}.json"

    def ler(self, modulo, impressao):
        try:
            conteudo = json.loads(self._arquivo(modulo, impressao).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return conteudo if conteudo.get("modulo") == modulo and conteudo.get("impressao") == impressao else None

    def gravar_aprovado(self, modulo, impressao, aprovacao):
        conteudo = {"modulo": modulo, "impressao": impressao, "resultado": "passou", **aprovacao}
        _gravar_atomico(self._arquivo(modulo, impressao), conteudo)


class MemoriaDeAnalises:
    def __init__(self, pasta):
        self.arquivo = Path(pasta) / "analises.json"
        self.itens = self._carregar()
        self.sujo = False

    def _carregar(self):
        try:
            return json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def obter(self, sha):
        bruto = self.itens.get(sha)
        return grafo.Analise.de_json(bruto) if bruto else None

    def guardar(self, sha, analise):
        self.itens[sha] = analise.para_json()
        self.sujo = True

    def salvar(self):
        if self.sujo:
            _gravar_atomico(self.arquivo, self.itens)
            self.sujo = False
