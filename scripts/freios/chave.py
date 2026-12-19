import hashlib
import json
import os
from dataclasses import dataclass

from scripts.freios import ambiente

IGNORADOS_NA_LISTAGEM = ("__pycache__", ".git", "node_modules", ".pytest_cache")
TAMANHO_MAXIMO_PARA_LER = 8_000_000


class Digestor:
    def __init__(self, raiz):
        self.raiz = raiz
        self._arquivos = {}

    def arquivo(self, rel):
        if rel not in self._arquivos:
            self._arquivos[rel] = self._ler(os.path.join(self.raiz, rel))
        return self._arquivos[rel]

    def _ler(self, caminho):
        if os.path.isdir(caminho):
            return "pasta"
        try:
            with open(caminho, "rb") as arquivo:
                return hashlib.sha256(arquivo.read()).hexdigest()
        except OSError:
            return "ausente"

    def pasta(self, rel):
        return listagem(os.path.join(self.raiz, rel))

    def existe(self, rel):
        return os.path.exists(os.path.join(self.raiz, rel))

    def externo(self, caminho):
        if caminho.endswith("/"):
            return listagem(caminho)
        return assinatura(caminho)


def listagem(caminho):
    try:
        nomes = sorted(n for n in os.listdir(caminho) if n not in IGNORADOS_NA_LISTAGEM)
    except OSError:
        return "ausente"
    return hashlib.sha256("\0".join(nomes).encode("utf-8", errors="replace")).hexdigest()


def assinatura(caminho):
    try:
        info = os.stat(caminho)
    except OSError:
        return "ausente"
    if info.st_size <= TAMANHO_MAXIMO_PARA_LER and os.path.isfile(caminho):
        with open(caminho, "rb") as arquivo:
            return hashlib.sha256(arquivo.read()).hexdigest()
    return f"{info.st_size}:{info.st_mtime_ns}"


@dataclass
class Entrada:
    digestor: object
    caminho: str
    fechamento: object
    dados: object
    impressao: str


def parte_do_modulo(entrada):
    return {entrada.caminho: entrada.digestor.arquivo(entrada.caminho)}


def parte_do_fechamento(entrada):
    return {a: entrada.digestor.arquivo(a) for a in sorted(entrada.fechamento.arquivos)}


def parte_dos_dados(entrada):
    digestor, dados = entrada.digestor, entrada.dados
    partes = {f"arquivo:{a}": digestor.arquivo(a) for a in sorted(dados.arquivos)}
    partes.update({f"pasta:{p}": digestor.pasta(p) for p in sorted(dados.pastas)})
    partes.update({f"ausente:{a}": digestor.existe(a) for a in sorted(dados.ausentes)})
    fora = dados.absolutos | set(entrada.fechamento.absolutos)
    partes.update({f"fora:{a}": digestor.externo(a) for a in sorted(fora)})
    return partes


def parte_das_variaveis(entrada):
    return {f"var:{nome}": valor for nome, valor in ambiente.variaveis_da_chave().items()}


def parte_da_existencia(entrada):
    return {f"existe:{c}": entrada.digestor.existe(c) for c in sorted(entrada.fechamento.candidatos)}


def parte_do_ambiente(entrada):
    return {"ambiente": entrada.impressao}


PARTES = (
    parte_do_modulo, parte_do_fechamento, parte_dos_dados, parte_das_variaveis, parte_da_existencia, parte_do_ambiente,
)


def calcular(entrada):
    corpo = {}
    for parte in PARTES:
        corpo.update(parte(entrada))
    return hashlib.sha256(json.dumps(corpo, sort_keys=True).encode()).hexdigest()
