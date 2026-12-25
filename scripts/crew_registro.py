import json
import os

Fail = None
crew = None


def acrescentar(caminho, entradas):
    linhas = "".join(json.dumps(entrada, ensure_ascii=False) + "\n" for entrada in entradas).encode("utf-8")
    if not linhas:
        return
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "a+b") as arquivo:
        if arquivo.seek(0, os.SEEK_END):
            arquivo.seek(-1, os.SEEK_END)
            linhas = linhas if arquivo.read(1) == b"\n" else b"\n" + linhas
        arquivo.write(linhas)
