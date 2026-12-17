import numpy as np

from scripts.video.conferir.base import LIMITES, indice, limiar_de_fala, mmss
from scripts.video.conferir.bordas import mascara_de_fala, quieto_ao_redor
from scripts.video.conferir.cortes import trechos_no_video, trocas_de_cena
from scripts.video.conferir.som import mediana_da_fala


def troca_de_passada(t, prox, salto_s):
    if prox is None:
        return False
    if t["fonte"] != prox["fonte"]:
        return True
    return prox["inicio"] < t["fim"] - 0.005 or prox["inicio"] - t["fim"] >= salto_s


def emendas_de_passada(P):
    lim = LIMITES["passada"]
    saida = []
    for tr in trechos_no_video(P):
        k = tr["k"]
        prox = P.trechos[k + 1] if k + 1 < len(P.trechos) else None
        if troca_de_passada(P.trechos[k], prox, lim["salto_s"]):
            saida.append({"de": tr["num"], "para": tr["num"] + 1, "t": tr["t1"], "cena": tr["cena"], "tela_de": P.trechos[k]["tela"], "tela_para": prox["tela"]})
    return saida


def nivel_da_fala(db, corte, a, b):
    return mediana_da_fala(db[max(indice(a), 0):max(indice(b), 0)], corte)


def nivel_da_sala(db, fala, a, b, minimo):
    i, j = max(indice(a), 0), max(indice(b), 0)
    quieto = db[i:j][~fala[i:j]]
    return float(np.median(quieto)) if len(quieto) >= minimo else None


def medir_emenda(db, fala, corte, t):
    lim = LIMITES["passada"]
    antes, depois = quieto_ao_redor(fala, t)
    jv, js = lim["janela_volume_s"], lim["janela_sala_s"]
    volume = (nivel_da_fala(db, corte, t - jv, t), nivel_da_fala(db, corte, t, t + jv))
    sala = (nivel_da_sala(db, fala, t - js, t, lim["quadros_sala_minimos"]), nivel_da_sala(db, fala, t, t + js, lim["quadros_sala_minimos"]))
    return {"pausa": antes + depois, "volume": volume, "sala": sala}


def julgar_emenda(m):
    lim = LIMITES["passada"]
    achados = []
    if m["pausa"] < lim["pausa_s"] - 1e-9:
        achados.append(f"o corte não cai numa pausa: {m['pausa']:.3f} s de silêncio em volta, pedido {lim['pausa_s']:.3f} s")
    for chave, nome, teto in (("volume", "volume da fala", lim["volume_db"]), ("sala", "tom de sala", lim["sala_db"])):
        a, b = m[chave]
        if a is not None and b is not None and abs(b - a) > teto + 1e-9:
            achados.append(f"{nome} muda {abs(b - a):.1f} dB ({a:.1f} → {b:.1f} dB), no máximo {teto:.1f} dB")
    return achados


def nao_medidas(m):
    return [nome for chave, nome in (("volume", "volume"), ("sala", "tom de sala")) if None in m[chave]]


def conferir_emendas_de_passada(c):
    P = c.parte
    emendas = emendas_de_passada(P)
    db = c.db()
    fala, corte = mascara_de_fala(db, trocas_de_cena(P)), limiar_de_fala(db)
    saida = []
    for e in emendas:
        m = medir_emenda(db, fala, corte, e["t"])
        saida.append({**e, "medidas": m, "achados": julgar_emenda(m)})
    return saida


def linha(e):
    return f"do trecho {e['de']} para o {e['para']} (cena {e['cena']}, {mmss(e['t'])})"
