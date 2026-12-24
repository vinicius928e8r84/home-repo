import glob
import os

Fail = None
crew = None

FORA_DA_PASTA = (os.path.join("video", "revisar", "sem_conferir.py"),)
PASTA = os.path.dirname(os.path.abspath(__file__))


def carimbos():
    marcas = {}
    for caminho in [*glob.glob(os.path.join(PASTA, "*.py")), *(os.path.join(PASTA, nome) for nome in FORA_DA_PASTA)]:
        if os.path.basename(caminho).startswith("test_"):
            continue
        try:
            arquivo = os.stat(caminho)
        except OSError:
            continue
        marcas[caminho] = (arquivo.st_mtime_ns, arquivo.st_size)
    return marcas
