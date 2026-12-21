import multiprocessing
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing

from scripts.video.conferir.cinza import quadros_em_cinza
from scripts.video.conferir.varredura import Varredura, medir_quadro, permite_as_janelas

QUADROS_POR_LOTE = 4


def medir_lote(lote):
    return [(k, medir_quadro(y)) for k, y in lote]


def lotes_de_mapa(fluxo, v):
    lote = []
    for k, y in fluxo:
        v.total += 1
        if v.permite is not None and not v.permite(k / v.taxa):
            continue
        lote.append((k, y))
        if len(lote) == QUADROS_POR_LOTE:
            yield lote
            lote = []
    if lote:
        yield lote


def juntar_o_primeiro(v, fila):
    for k, medido in fila.popleft().result():
        if medido is not None:
            v.juntar(k, medido)


def varrer_em_pedacos(video, janelas, pedacos, pasta=""):
    v = Varredura(permite_as_janelas(janelas))
    fila = deque()
    with ProcessPoolExecutor(pedacos, mp_context=multiprocessing.get_context("fork")) as equipe, closing(quadros_em_cinza(video, v.taxa, 0.0, pasta)) as fluxo:
        for lote in lotes_de_mapa(fluxo, v):
            fila.append(equipe.submit(medir_lote, lote))
            if len(fila) >= 2 * pedacos:
                juntar_o_primeiro(v, fila)
        while fila:
            juntar_o_primeiro(v, fila)
    return v.resultado()
