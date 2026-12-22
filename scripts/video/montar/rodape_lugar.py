import numpy as np

from scripts.video.montar.compor import Base, e_de_mapa
from scripts.video.montar.geo import geo_do

TOLERANCIA = 24
AMOSTRAS = 14


def horas_do_mapa(mapa):
    a = [x[0] for x in mapa.get("ancoras") or []] + [x[1] for x in mapa.get("ancoras") or []]
    if not a:
        return (0.0,)
    return tuple(min(a) + (max(a) - min(a)) * i / (AMOSTRAS - 1) for i in range(AMOSTRAS))


def tinta(quadro, fundo):
    return np.abs(quadro.astype(np.int16) - np.asarray(fundo, dtype=np.int16)).max(axis=2) > TOLERANCIA


def tinta_em(mascara, caixa):
    x0, y0, x1, y1 = caixa
    return int(mascara[max(0, y0):y1, max(0, x0):x1].sum())


def escolher(mascara, tamanho, candidatos, margem):
    w, h = tamanho
    caixas = [(x - margem, y - margem, x + w + margem, y + h + margem) for x, y in candidatos]
    medidas = [tinta_em(mascara, c) for c in caixas]
    melhor = min(range(len(caixas)), key=lambda i: (medidas[i], i))
    return tuple(candidatos[melhor]), medidas[melhor]


def mascara_da_cena(P, t):
    p = {"k": t["i"], "cena": t["cena"], "tela": t["tela"]}
    base, g = Base(P, p), geo_do(P, t)
    try:
        quadros = [base.quadro(1e9, s) for s in horas_do_mapa(P.cenas[t["cena"]]["mapa"])] if base.pronto else [base.quadro(1e9, 0.0)]
    finally:
        base.fechar()
    m = np.zeros(quadros[0].shape[:2], dtype=bool)
    for q in quadros:
        m |= tinta(q, base.fundo)
    if g and g.get("dono"):
        x0, y0, x1, y1 = g["dono"]
        m[y0:y1, x0:x1] = True
    return m


def lugar(P, cena, tamanho):
    et = P.pd.etiqueta
    padrao = (et.x, et.y)
    t = next((t for t in P.trechos if t["cena"] == cena and e_de_mapa(P, {"tela": t["tela"]})), None)
    if t is None:
        return padrao
    pos, tinta_achada = escolher(mascara_da_cena(P, t), tamanho, [tuple(c) for c in et.lugares], et.margem_livre)
    return pos
