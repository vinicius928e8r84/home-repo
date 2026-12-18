import json
import os
import pickle
import subprocess
import sys
import tempfile
from contextlib import closing

import numpy as np

from scripts.video.conferir import fundo
from scripts.video.conferir.base import LIMITES, ErroDeConferencia, sondar
from scripts.video.conferir.cinza import ALTURA, LARGURA, quadros_em_cinza
from scripts.video.conferir.varredura import Varredura, medir_quadro, permite_as_janelas

FOLGA_S = 1.0
LINHAS, COLUNAS = -(-ALTURA // fundo.PASSO), -(-LARGURA // fundo.PASSO)


def fronteiras(quadros, pedacos):
    cortes = [round(i * quadros / pedacos) for i in range(pedacos)]
    return list(zip(cortes, cortes[1:] + [None]))


def pedaco(video, janelas, trecho, onde):
    ini, fim = trecho
    destino, pasta = onde
    taxa = LIMITES["quadros"]["taxa"]
    permite = permite_as_janelas(janelas)
    inicio = max(ini - round(FOLGA_S * taxa), 0)
    total, achados = 0, []
    with open(destino, "wb") as arquivo, closing(quadros_em_cinza(video, taxa, inicio / taxa, pasta)) as fluxo:
        for j, y in fluxo:
            k = inicio + j
            if fim is not None and k >= fim:
                break
            if k < ini:
                continue
            total += 1
            if permite is not None and not permite(k / taxa):
                continue
            medido = medir_quadro(y)
            if medido is not None:
                arquivo.write(medido["s"].tobytes())
                achados.append((k, medido["nivel"], medido["regioes"], medido["vistos"], medido["seta"]))
    return total, achados


def juntar_pedaco(v, achados, destino):
    if not achados:
        return
    quadros = np.memmap(destino, np.uint8, "r", shape=(len(achados), LINHAS, COLUNAS))
    for i, (k, nivel, regioes, vistos, seta) in enumerate(achados):
        v.juntar(k, {"s": quadros[i], "nivel": nivel, "regioes": regioes, "vistos": vistos, "seta": seta})


def lancar(video, janelas, trecho, onde):
    pedido = json.dumps([str(video), janelas, list(trecho), list(onde)])
    return subprocess.Popen([sys.executable, "-m", "scripts.video.conferir.varredura_pedacos", pedido], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def esperar(processos):
    erros = []
    for p in processos:
        _, erro = p.communicate()
        if p.returncode:
            erros.append(erro.decode("utf-8", "replace").strip().splitlines()[-1:] or [f"saiu com {p.returncode}"])
    if erros:
        for p in processos:
            p.kill()
        raise ErroDeConferencia(f"um pedaço da varredura falhou: {erros[0][0]}")


def varrer_em_pedacos(video, janelas, pedacos, pasta=""):
    taxa = LIMITES["quadros"]["taxa"]
    quadros = int(float(sondar(video)["format"]["duration"]) * taxa)
    partes = fronteiras(quadros, pedacos)
    v = Varredura(permite_as_janelas(janelas))
    with tempfile.TemporaryDirectory() as pasta:
        destinos = [os.path.join(pasta, f"s{i}") for i in range(len(partes))]
        esperar([lancar(video, janelas, trecho, (destinos[i], pasta)) for i, trecho in enumerate(partes)])
        for destino in destinos:
            with open(destino + ".pkl", "rb") as arquivo:
                total, achados = pickle.load(arquivo)
            v.total += total
            juntar_pedaco(v, achados, destino + ".bin")
    return v.resultado()


def principal(pedido):
    video, janelas, trecho, (destino, pasta) = json.loads(pedido)
    janelas = None if janelas is None else [tuple(j) for j in janelas]
    resultado = pedaco(video, janelas, trecho, (destino + ".bin", pasta))
    with open(destino + ".pkl", "wb") as arquivo:
        pickle.dump(resultado, arquivo)


if __name__ == "__main__":
    principal(sys.argv[1])
