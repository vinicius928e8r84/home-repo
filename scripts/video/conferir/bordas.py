import numpy as np

from scripts.video.conferir.base import LIMITES, indice, limiar_de_fala, mmss
from scripts.video.conferir.cortes import trechos_no_video, trocas_de_cena

PASSO = 0.005


def mascara_de_fala(db, trocas):
    s = LIMITES["som"]
    forte = float(np.percentile(db, s["percentil_forte"]))
    fala = db >= limiar_de_fala(db)
    for t in trocas:
        a, b = indice(t - s["whoosh_antes_s"]), indice(t + s["whoosh_depois_s"])
        fala[a:b] = db[a:b] >= forte - s["abaixo_do_forte_whoosh_db"]
    return fala


def quieto_ao_redor(fala, t):
    i = min(max(indice(t), 0), len(fala) - 1)
    if fala[i]:
        return 0.0, 0.0
    a = b = i
    while a > 0 and not fala[a - 1]:
        a -= 1
    while b < len(fala) - 1 and not fala[b + 1]:
        b += 1
    return (i - a) * PASSO, (b - i) * PASSO


def _medir(fala, tr):
    antes = quieto_ao_redor(fala, tr["t0"])[1]
    depois = quieto_ao_redor(fala, tr["t1"])[0]
    internos = [(t, sum(quieto_ao_redor(fala, t))) for t, tipo in tr["internos"] if tipo == "f"]
    return antes, depois, internos


def _linha(tr, valores):
    antes, depois, _ = valores
    return f"trecho {tr['num']} (cena {tr['cena']}, {mmss(tr['t0'])}): {antes:.2f} s antes da fala e {depois:.2f} s depois"


def medir_bordas(c):
    P = c.parte
    fala = mascara_de_fala(c.db(), trocas_de_cena(P))
    pre, folga = P.pd.ritmo.pre, P.pd.ritmo.folga
    tol = LIMITES["bordas"]["tolerancia_s"]
    curtos, violacoes = [], []
    for tr in trechos_no_video(P):
        v = _medir(fala, tr)
        if v[0] < pre - tol:
            curtos.append(f"{_linha(tr, v)}; pedido {pre:.2f} s")
        if tr["emenda"] != "," and v[1] < folga - tol:
            violacoes.append(f"{_linha(tr, v)}; pedido {folga:.2f} s depois")
        violacoes += [f"corte de pausa em {mmss(t)} (trecho {tr['num']}): {s:.2f} s de silêncio, pedido {folga + pre:.2f} s"
                      for t, s in v[2] if s < folga + pre - tol]
    return curtos, violacoes


def conferir_bordas(c):
    if c.parte is None:
        c.rel.sem_medida("regras", "3 folgas medidas no som", "sem a lista de cortes (--parte) não sei onde cada trecho começa e termina")
        return
    curtos, violacoes = medir_bordas(c)
    pre, folga = c.parte.pd.ritmo.pre, c.parte.pd.ritmo.folga
    c.rel.trava("regras", f"3 folga de {folga:.2f} s depois da última palavra", violacoes, "todo fim de frase tem a folga, medida no som do vídeo")
    c.rel.aviso("regras", f"3 folga de {pre:.2f} s antes da primeira palavra", curtos, "todo começo tem a folga, medida no som do vídeo")
