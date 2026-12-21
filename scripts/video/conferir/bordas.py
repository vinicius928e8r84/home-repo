import numpy as np

from scripts.video.conferir.base import LIMITES, indice, limiar_de_fala, mmss
from scripts.video.conferir.cortes import trechos_no_video, trocas_de_cena
from scripts.video.montar.plano import piso_da_folga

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
    return f"trecho {tr['num']} (cena {tr['cena']}, corte em {mmss(tr['t1'])}): {antes:.2f} s antes da fala e {depois:.2f} s depois"


def comeco_curto(tr, antes, pre, tol):
    plano_diz = tr.get("pre_plano")
    if plano_diz is not None and plano_diz < pre - 0.005:
        return f"trecho {tr['num']} (cena {tr['cena']}, {mmss(tr['t0'])}): {plano_diz:.2f} s antes da primeira palavra na gravação, pedido {pre:.2f} s"
    if antes < pre - tol:
        return f"trecho {tr['num']} (cena {tr['cena']}, {mmss(tr['t0'])}): {antes:.2f} s antes da fala medidos no som do vídeo, pedido {pre:.2f} s"
    return None


def comeco_com_tom_de_sala(tr, pre):
    gravado = tr.get("gravado_antes")
    if gravado is None:
        return None
    return (f"trecho {tr['num']} (cena {tr['cena']}, {mmss(tr['t0'])}): a gravação só tem {gravado:.2f} s de silêncio antes da primeira palavra; "
            f"o começo leva {pre - gravado:.2f} s de tom de sala do próprio original (folga pedida {pre:.2f} s)")


def folga_de_tom_de_sala(tr, folga):
    enxerto = tr.get("enxerto")
    if enxerto is None:
        return None
    gravado = tr.get("gravado_depois")
    dito = f"a gravação só tem {gravado:.2f} s de silêncio depois da última palavra; " if gravado is not None else ""
    return f"trecho {tr['num']} (cena {tr['cena']}, {mmss(tr['t1'])}): {dito}o fim leva {enxerto:.2f} s de tom de sala do próprio original (folga pedida {folga:.2f} s)"


def medir_bordas(c):
    P = c.parte
    fala = mascara_de_fala(c.db(), trocas_de_cena(P))
    pre, folga = P.pd.ritmo.pre, P.pd.ritmo.folga
    tol = LIMITES["bordas"]["tolerancia_s"]
    curtos, violacoes, salas, comecos = [], [], [], []
    for tr in trechos_no_video(P):
        v = _medir(fala, tr)
        curto = comeco_curto(tr, v[0], pre, tol)
        if curto:
            curtos.append(curto)
        elif comeco_com_tom_de_sala(tr, pre):
            comecos.append(comeco_com_tom_de_sala(tr, pre))
        piso = piso_da_folga(P, P.trechos[tr["k"]])
        if not tr["continua"] and v[1] < piso - tol:
            violacoes.append(f"{_linha(tr, v)}; pedido {piso:.2f} s depois")
        elif not tr["continua"] and folga_de_tom_de_sala(tr, folga):
            salas.append(folga_de_tom_de_sala(tr, folga))
        violacoes += [f"corte de pausa em {mmss(t)} (trecho {tr['num']}): {s:.2f} s de silêncio, pedido {folga + pre:.2f} s"
                      for t, s in v[2] if s < folga + pre - tol]
    return curtos, violacoes, (salas, comecos)


def conferir_bordas(c):
    if c.parte is None:
        c.rel.sem_medida("regras", "3 folgas medidas no som", "sem a lista de cortes (--parte) não sei onde cada trecho começa e termina")
        return
    curtos, violacoes, (salas, comecos) = medir_bordas(c)
    pre, folga = c.parte.pd.ritmo.pre, c.parte.pd.ritmo.folga
    c.rel.trava("regras", f"3 folga de {folga:.2f} s depois da última palavra", violacoes, "todo fim de frase tem a folga, medida no som do vídeo")
    if not violacoes and salas:
        c.rel.itens[-1]["detalhes"] = salas
    c.rel.trava("regras", f"3 folga de {pre:.2f} s antes da primeira palavra", curtos, "todo começo tem a folga, medida no som do vídeo")
    if not curtos and comecos:
        c.rel.itens[-1]["detalhes"] = comecos
