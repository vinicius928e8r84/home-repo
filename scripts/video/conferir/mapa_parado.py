import numpy as np

from scripts.video.conferir import cinza
from scripts.video.conferir.base import LIMITES, PASSO_S, limiar_de_fala, mmss
from scripts.video.conferir.cortes import pecas_no_video
from scripts.video.conferir.imagem import corridas
from scripts.video.conferir.parada import linhas_com_imagem, mapa_da_parte
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.geo import geo_do

NOME = "mapa parado ou com salto (área do mapa, fora da caixa do dono)"


def janelas_do_plano(P):
    de_mapa = LIMITES["parada"]["telas_de_mapa"]
    return [(s["v0"], P.telas[s["tela"]].get("conta_como", s["tela"]) in de_mapa, (geo_do(P, P.trechos[s["k"]]) or {}).get("dono")) for s in pecas_no_video(P)]


def janela_em(janelas, t):
    return next((j for j in reversed(janelas) if j[0] <= t), (0.0, False, None))


def celulas(quadro):
    lado = LIMITES["mapa_parado"]["lado_px"]
    altura = cinza.ALTURA * linhas_com_imagem() // LIMITES["parada"]["grade"][1] // lado * lado
    return quadro[:altura].reshape(altura // lado, lado, cinza.LARGURA // lado, lado).mean(axis=(1, 3), dtype=np.float32)


def livres(forma, dono):
    livre = np.ones(forma, bool)
    if dono:
        lado = LIMITES["mapa_parado"]["lado_px"]
        x0, y0, x1, y1 = dono
        livre[y0 // lado:-(-y1 // lado), x0 // lado:-(-x1 // lado)] = False
    return livre


def medir(quadros, janelas):
    lim, serie, antes = LIMITES["mapa_parado"], [], None
    for k, y in quadros:
        t, atual = k / lim["taxa"], celulas(y)
        if antes is not None:
            (_, mapa, dono), (_, mapa0, dono0) = janela_em(janelas, t), janela_em(janelas, t - 1 / lim["taxa"])
            livre = livres(atual.shape, dono) & livres(atual.shape, dono0)
            mudou = (np.abs(atual - antes[0]) > lim["nivel"])[livre]
            serie.append((t, bool(mapa and mapa0), float(mudou.mean()) if mudou.size else 0.0))
        antes = (atual,)
    return serie


def fala_por_passo(db, duracao):
    n, corte = round(1 / LIMITES["mapa_parado"]["taxa"] / PASSO_S), limiar_de_fala(db)
    return [float((db[i * n:(i + 1) * n] >= corte).mean()) for i in range(int(duracao * LIMITES["mapa_parado"]["taxa"]))]


def com_peca(pecas, a, b):
    lim = LIMITES["mapa_parado"]
    return any(a + lim["peca_depois_do_inicio_s"] < p < b - lim["peca_antes_do_fim_s"] for p in pecas)


def parados(serie, pecas, fala):
    lim, achados = LIMITES["mapa_parado"], []
    quieto = [mapa and f <= 0 for _, mapa, f in serie]
    for a, b in corridas(quieto, lim["taxa"]):
        t0, t1 = serie[round(a * lim["taxa"])][0] - 1 / lim["taxa"], serie[round(b * lim["taxa"]) - 1][0]
        falado = np.mean(fala[round(t0 * lim["taxa"]):round(t1 * lim["taxa"])] or [0.0])
        if t1 - t0 > lim["quieto_s"] and falado >= lim["fala_minima"] and com_peca(pecas, t0, t1):
            achados.append(f"mapa sem mudança por {t1 - t0:.1f} s, de {mmss(t0)} a {mmss(t1)}, com fala e com peça planejada no meio (o limite é {lim['quieto_s']:g} s)")
    return achados


def saltos(serie, pecas, inicios):
    lim, achados = LIMITES["mapa_parado"], []
    for i, (t, mapa, f) in enumerate(serie):
        if not mapa or f < lim["salto"] or any(-0.01 <= t - b <= lim["fronteira_s"] for b in inicios) or any(t - lim["peca_antes_do_salto_s"] <= p <= t + lim["peca_depois_do_salto_s"] for p in pecas):
            continue
        antes = 0
        while i - antes - 1 >= 0 and serie[i - antes - 1][1] and serie[i - antes - 1][2] <= 0:
            antes += 1
        if antes / lim["taxa"] >= lim["quieto_antes_do_salto_s"]:
            achados.append(f"salto brusco em {mmss(t)}: {f:.0%} da área do mapa muda de uma vez depois de {antes / lim['taxa']:g} s parada, sem peça planejada nem troca de peça")
    return achados


def conferir_mapa_parado(c):
    if c.parte is None:
        return c.rel.sem_medida("estilo", NOME, "sem a lista de cortes (--parte) não sei onde estão as cenas de mapa")
    if not c.parte.geo_arq.is_file():
        return c.rel.sem_medida("estilo", NOME, f"não achei {c.parte.geo_arq}: rode o montar antes, para saber onde fica a caixa do dono")
    try:
        janelas, pecas = janelas_do_plano(c.parte), mapa_da_parte(c.parte)[1]
    except ErroDeMontagem as erro:
        return c.rel.sem_medida("estilo", NOME, f"a lista de cortes não fecha: {erro}")
    serie = medir(cinza.quadros_do(c, LIMITES["mapa_parado"]["taxa"]), janelas)
    achados = parados(serie, pecas, fala_por_passo(c.db(), c.duracao())) + saltos(serie, pecas, [j[0] for j in janelas])
    c.rel.aviso("estilo", NOME, achados, f"nenhum trecho de mapa parado por mais de {LIMITES['mapa_parado']['quieto_s']:g} s com peça planejada, nem salto brusco depois de parado")
