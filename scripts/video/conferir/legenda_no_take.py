import numpy as np

from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.montar.plano import plano
from scripts.video.montar.tempo import no_corte
from scripts.video.montar.velocidade import saida

NOME = "legenda igual à fala, palavra por palavra"


def som_mantido(fonte, ini, fim, mantidos):
    db, limiar = fonte.db, fonte.limiar
    a, b = int(round(ini * 100)), int(round(fim * 100))
    tempos = np.arange(a, max(b, a + 1))
    com_som = db[np.clip(tempos, 0, len(db) - 1)] >= limiar
    total = int(com_som.sum())
    if total == 0:
        return total / 100, 1.0
    dentro = np.zeros(len(tempos), bool)
    for x, y in mantidos:
        dentro |= (tempos / 100 >= x) & (tempos / 100 < y)
    return total / 100, int((com_som & dentro).sum()) / total


def palavras_sem_som(P, segs):
    lim, fps = LIMITES["fala"], P.pd.quadro.fps
    mantidos = {}
    for s in segs:
        mantidos.setdefault(s["k"], []).append((s["f0"] / fps, (s["f0"] + s["n"]) / fps))
    achados = []
    for t in P.trechos:
        fonte = P.fontes[t["fonte"]]
        for w in P.palavras_do(t):
            som, fracao = som_mantido(fonte, w["s"], w["e"], mantidos.get(t["i"], []))
            if som >= lim["legenda_som_piso_s"] and fracao < lim["legenda_som_minimo"]:
                quando = saida(P, no_corte(segs, t["i"], w["s"], fps))
                achados.append(f"“{w['w']}” em {mmss(quando)}: está na legenda, mas só {fracao:.0%} do som dela ({som:.2f} s) ficou no corte")
    return achados


def conferir_legenda_no_take(c):
    P = c.parte
    achados = palavras_sem_som(P, plano(P)[0])
    c.rel.trava("estilo", NOME, achados, f"toda palavra da legenda tem o som dela no corte (no mínimo {LIMITES['fala']['legenda_som_minimo']:.0%}), medido no take de onde ela veio")
