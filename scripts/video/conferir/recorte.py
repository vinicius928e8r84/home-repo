import numpy as np

from scripts.video import regras
from scripts.video.conferir import cinza, janelas
from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.conferir.cortes import pecas_no_video

NOME = "recorte do dono sem mão cortada em reta"
GRUPO = "dono"
TRAVA = "recorte-do-dono"


def janelas_cheias(mascara, n, eixo):
    m = mascara if eixo == 0 else mascara.T
    com_borda = np.concatenate([np.ones((n - 1, m.shape[1]), np.int32), m, np.ones((n - 1, m.shape[1]), np.int32)])
    soma = np.concatenate([np.zeros((1, m.shape[1]), np.int32), np.cumsum(com_borda, axis=0, dtype=np.int32)])
    return (soma[n:] - soma[:-n]) == n


def bordas_do_eixo(claro, escuro, eixo):
    n = LIMITES["recorte"]["espessura"]
    cheia = janelas_cheias(claro, n, eixo)
    esc = escuro if eixo == 0 else escuro.T
    altura = len(esc)
    de_cima = np.zeros_like(esc)
    de_baixo = np.zeros_like(esc)
    de_cima[1:] = cheia[n:n - 1 + altura] & esc[:-1]
    de_baixo[:-1] = cheia[:altura - 1] & esc[1:]
    return de_cima, de_baixo


def maior_corrida(linhas):
    piso = LIMITES["recorte"]["reta_minima_px"]
    candidatas = np.where(linhas.sum(axis=1) >= piso)[0]
    if not len(candidatas):
        return 0, 0, 0
    sub = linhas[candidatas]
    colunas = np.arange(sub.shape[1], dtype=np.int32)
    ultima_sem = np.maximum.accumulate(np.where(sub, -1, colunas), axis=1)
    corrida = np.where(sub, colunas - ultima_sem, 0)
    i = int(corrida.max(axis=1).argmax())
    fim = int(corrida[i].argmax())
    return int(corrida[i, fim]), int(candidatas[i]), fim - int(corrida[i, fim]) + 1


def reta_do_eixo(claro, escuro, eixo):
    melhor = (0, 0, 0)
    for linhas in bordas_do_eixo(claro, escuro, eixo):
        achada = maior_corrida(linhas)
        if achada[0] > melhor[0]:
            melhor = achada
    return melhor


def medir_quadro(y):
    lim = LIMITES["recorte"]
    x0, y0, x1, y1 = lim["regiao"]
    regiao = y[y0:y1, x0:x1]
    claro, escuro = regiao > lim["claro"], regiao <= lim["escuro"]
    h, v = reta_do_eixo(claro, escuro, 0), reta_do_eixo(claro, escuro, 1)
    if h[0] >= v[0]:
        return {"reta": h[0], "eixo": "h", "onde": [h[2] + x0, h[1] + y0]}
    return {"reta": v[0], "eixo": "v", "onde": [v[1] + x0, v[2] + y0]}


def e_mao_cortada(m):
    lim = LIMITES["recorte"]
    return lim["reta_minima_px"] <= m["reta"] <= lim["reta_maxima_px"]


def agrupar(achados):
    lim = LIMITES["recorte"]
    grupos = []
    for k, m in achados:
        if grupos and k - grupos[-1][-1][0] <= lim["junta_quadros"]:
            grupos[-1].append((k, m))
        else:
            grupos.append([(k, m)])
    return [g for g in grupos if len(g) >= lim["quadros_minimos"]]


def trecho_do_grupo(g):
    taxa = LIMITES["recorte"]["taxa"]
    pior = max((m for _, m in g), key=lambda m: m["reta"])
    return {"de": g[0][0] / taxa, "ate": (g[-1][0] + 1) / taxa, **pior}


def dono_no_canto(P):
    taxa = LIMITES["recorte"]["taxa"]
    com_dono = [(round(s["v0"] * taxa, 6), round(s["v1"] * taxa, 6)) for s in pecas_no_video(P) if P.telas[s["tela"]].get("conta_como", s["tela"]) != "camera"]
    return lambda k: any(a <= k < b for a, b in com_dono)


def achar(fluxo, no_canto):
    achados, medidos = [], 0
    for k, y in fluxo:
        if not no_canto(k):
            continue
        medidos += 1
        m = medir_quadro(y)
        if e_mao_cortada(m):
            achados.append((k, m))
    return [trecho_do_grupo(g) for g in agrupar(achados)], medidos


def texto_do_trecho(t):
    lado = "horizontal" if t["eixo"] == "h" else "vertical"
    return f"{mmss(t['de'])} a {mmss(t['ate'])}: borda reta de {t['reta']} px na {lado}, em ({t['onde'][0]}, {t['onde'][1]}) do quadro; a mão do dono sai cortada em reta"


def experimental():
    return regras.experimental(TRAVA)


def conferir_recorte(c):
    lim = LIMITES["recorte"]
    if c.parte is None:
        c.rel.sem_medida(GRUPO, NOME, "passe --parte e --raiz: só mede onde a lista de cortes põe o dono no canto ou no motion")
        return
    largura, altura = cinza.tamanho_do_video(c.sonda())
    if (largura, altura) != tuple(lim["quadro"]):
        c.rel.sem_medida(GRUPO, NOME, f"o vídeo é {largura}x{altura}: a região do recorte vale para {lim['quadro'][0]}x{lim['quadro'][1]}")
        return
    no_canto, taxa = dono_no_canto(c.parte), lim["taxa"]
    trechos, medidos = achar(cinza.quadros_do(c, taxa, faixas=janelas.faixas(c)), lambda k: no_canto(k) and janelas.mede(c, k / taxa, (k + 1) / taxa))
    if getattr(c, "janelas", None) is not None:
        medidos = sum(1 for k in range(round(cinza.duracao_do_video(c.sonda()) * taxa)) if no_canto(k))
    registrar = c.rel.trava_experimental if experimental() else c.rel.trava
    registrar(GRUPO, NOME, [texto_do_trecho(t) for t in trechos], f"{medidos} quadros com o dono no canto ou no motion, nenhum com borda reta entre {lim['reta_minima_px']} e {lim['reta_maxima_px']} px")
