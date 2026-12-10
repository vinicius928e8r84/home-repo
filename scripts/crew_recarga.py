import glob
import os

Fail = None
crew = None

PASTA = os.path.dirname(os.path.abspath(__file__))


def carimbos():
    marcas = {}
    for caminho in glob.glob(os.path.join(PASTA, "*.py")):
        if os.path.basename(caminho).startswith("test_"):
            continue
        try:
            arquivo = os.stat(caminho)
        except OSError:
            continue
        marcas[caminho] = (arquivo.st_mtime_ns, arquivo.st_size)
    return marcas
