import hashlib
import importlib.metadata
import platform
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ARQUIVOS_DA_MAQUINARIA = ("ambiente.py", "chave.py", "dados.py", "executor.py", "grafo.py", "gravador.py", "rapido.py", "registro.py")


def versoes_instaladas():
    pares = set()
    for distribuicao in importlib.metadata.distributions():
        nome = distribuicao.metadata["Name"]
        if nome:
            pares.add(f"{nome.lower()}=={distribuicao.version}")
    return sorted(pares)


def hash_da_maquinaria():
    resumo = hashlib.sha256()
    for nome in ARQUIVOS_DA_MAQUINARIA:
        caminho = PASTA / nome
        resumo.update(nome.encode() + b"\0" + (caminho.read_bytes() if caminho.exists() else b"-") + b"\0")
    return resumo.hexdigest()


def impressao(versoes=None):
    partes = [
        sys.version,
        str(Path(sys.executable).resolve()),
        platform.platform(),
        hash_da_maquinaria(),
        *(versoes() if versoes else versoes_instaladas()),
    ]
    return hashlib.sha256("\n".join(partes).encode()).hexdigest()
