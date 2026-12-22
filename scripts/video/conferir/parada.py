from itertools import pairwise

import numpy as np

from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.conferir.cortes import pecas_no_video
from scripts.video.conferir.imagem import corridas
from scripts.video.montar import chave_do_mapa
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.revelacao import revelacoes
from scripts.video.montar.velocidade import saida

FOLGA = 1e-6
JUNTA = 1e-3


def linhas_com_imagem():
    lim = LIMITES["parada"]
    return round(lim["grade"][1] * (1 - lim["faixa_legenda"]))


def quadros_que_mudaram(celulas):
    sem_legenda = np.asarray(celulas)[:, :linhas_com_imagem(), :]
    return (sem_legenda > LIMITES["parada"]["celula_fracao"]).any(axis=(1, 2))


def trechos_sem_mudanca(celulas, taxa):
    return corridas(~quadros_que_mudaram(celulas), taxa)


def pecas_novas(P, s, revelacao):
    if s.get("cob") is not None:
        ts = [e["t"] for e in P.coberturas[s["cob"]]["els"]]
        if P.coberturas[s["cob"]].get("do_mapa"):
            ts += chave_do_mapa.entradas_no_trecho(P, s)
    else:
        ts = [e["t"] for e in revelacao.get(s["cena"], {}).get("els", [])]
    for i in s.get("mot", []):
        ts += [e["t"] for e in P.motions[i]["els"]]
    return ts


def mapa_da_parte(P):
    revelacao = revelacoes(P)
    de_mapa = LIMITES["parada"]["telas_de_mapa"]
    trechos, pecas, cena = [], [], None
    for s in pecas_no_video(P):
        if P.telas[s["tela"]].get("conta_como", s["tela"]) not in de_mapa:
            cena = None
            continue
        if trechos and abs(trechos[-1][1] - s["v0"]) < JUNTA:
            trechos[-1][1] = s["v1"]
        else:
            trechos.append([s["v0"], s["v1"]])
        pecas += [saida(P, t) for t in pecas_novas(P, s, revelacao)] + ([s["v0"]] if s["cena"] != cena else [])
        cena = s["cena"]
    return trechos, pecas


def esperas_sem_peca(trechos, pecas):
    esperas = []
    for a, b in trechos:
        ts = sorted({a, b, *[t for t in pecas if a < t < b]})
        esperas += [(y - x, x, y) for x, y in pairwise(ts)]
    return esperas


def conferir_tela_parada(c, im):
    lim = LIMITES["parada"]
    parados = trechos_sem_mudanca(im["celulas"], im["taxa"])
    maior = max(parados, key=lambda r: r[1] - r[0], default=(0.0, 0.0))
    demais = [f"tela sem mudança por {b - a:.1f} s a partir de {mmss(a)}, fora da faixa da legenda (o limite é {lim['sem_mudanca_s']:g} s)" for a, b in parados if b - a > lim["sem_mudanca_s"] + FOLGA]
    c.rel.trava("estilo", "2 tela sem mudança, fora da faixa da legenda", demais, f"o maior trecho sem mudança fora da faixa da legenda mede {maior[1] - maior[0]:.1f} s, em {mmss(maior[0])}")
    if c.parte is None:
        c.rel.sem_medida("estilo", "2 mapa sem peça nova", "passe --parte e --raiz: a medida sai da lista de cortes")
        return
    try:
        esperas = esperas_sem_peca(*mapa_da_parte(c.parte))
    except ErroDeMontagem as erro:
        c.rel.sem_medida("estilo", "2 mapa sem peça nova", f"a lista de cortes não fecha: {erro}")
        return
    longas = [f"mapa sem peça nova por {d:.1f} s, de {mmss(a)} a {mmss(b)} (o limite é {lim['mapa_sem_peca_s']:g} s)" for d, a, b in esperas if d > lim["mapa_sem_peca_s"] + FOLGA]
    pior = max(esperas, default=(0.0, 0.0, 0.0))
    c.rel.aviso("estilo", "2 mapa sem peça nova", longas, f"o mapa espera no máximo {pior[0]:.1f} s por uma peça nova, de {mmss(pior[1])} a {mmss(pior[2])}")
