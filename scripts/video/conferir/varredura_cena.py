import functools
import json
import os
import tempfile

import numpy as np

from scripts.video.conferir import cache, por_cena, varredura_pedacos
from scripts.video.conferir.base import LIMITES
from scripts.video.conferir.varredura import Varredura, permite_as_janelas

LIMITE_BYTES = 200 << 20


def recorte_das_janelas(janelas, cena):
    if janelas is None:
        return None
    return [j for j in janelas if por_cena.na_janela(cena, *j)]


def medir_cena(video, janelas, trecho):
    with tempfile.TemporaryDirectory() as pasta:
        destino = os.path.join(pasta, "s.bin")
        total, achados = varredura_pedacos.pedaco(video, janelas, trecho, (destino, ""))
        formato = (len(achados), varredura_pedacos.LINHAS, varredura_pedacos.COLUNAS)
        return total, achados, np.fromfile(destino, np.uint8).reshape(formato)


def ler_cena(destino):
    with np.load(destino, allow_pickle=False) as lido:
        total, achados = json.loads(str(lido["meta"]))
        return total, achados, lido["s"]


def guardar_cena(destino, feito):
    total, achados, s = feito
    if s.nbytes > LIMITE_BYTES:
        return
    meta = np.array(json.dumps([total, achados], default=cache.medir.nativo))
    cache.gravar_atomico(destino, lambda tmp: cache.salvar_npz_comprimido(tmp, {"s": s, "meta": meta}))


def lembrar_cena(pasta, chave, fazer):
    destino = cache.caminho(pasta, "varredura-cena", chave, "npz")
    if destino.is_file():
        return ler_cena(destino)
    feito = fazer()
    guardar_cena(destino, feito)
    return feito


def varrer(c, janelas, pasta, assinatura):
    taxa = LIMITES["quadros"]["taxa"]
    v = Varredura(permite_as_janelas(janelas))
    for cena in por_cena.cenas(c):
        trecho = (round(cena["ini"] * taxa), None if cena["fim"] is None else round(cena["fim"] * taxa))
        recorte = recorte_das_janelas(janelas, cena)
        chave = cache.chave((), ("varredura-cena", cena["chave"], recorte, assinatura))
        total, achados, s = lembrar_cena(pasta, chave, functools.partial(medir_cena, c.video, recorte, trecho))
        v.total += total
        for i, (k, nivel, regioes, vistos, seta) in enumerate(achados):
            v.juntar(k, {"s": s[i], "nivel": nivel, "regioes": regioes, "vistos": vistos, "seta": seta})
    return v.resultado()
