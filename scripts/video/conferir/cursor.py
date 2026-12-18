import json
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage

from scripts.video.conferir import morfologia
from scripts.video.conferir.base import LIMITES, mmss


def escalas():
    lim = LIMITES["cursor"]
    base = np.array(json.loads(Path(__file__).with_name("cursor-modelo.json").read_text(encoding="utf-8")), np.float32)
    feitas = []
    for e in lim["escalas"]:
        t = ndimage.zoom(base, e, order=1) if e != 1.0 else base
        ys, xs = np.where(t >= lim["brilho_do_miolo"])
        z = t - t.mean()
        feitas.append({"t": z, "norma": float(np.sqrt((z * z).sum())), "miolo": (int(ys.min()), int(xs.min()), int(ys.max()) + 1, int(xs.max()) + 1)})
    return feitas


MODELOS = escalas()


def correlacao(y, modelo, topo, esquerda):
    h, l = modelo["t"].shape
    if topo < 0 or esquerda < 0 or topo + h > y.shape[0] or esquerda + l > y.shape[1]:
        return 0.0
    p = y[topo:topo + h, esquerda:esquerda + l].astype(np.float32)
    p = p - p.mean()
    fim = float(np.sqrt((p * p).sum())) * modelo["norma"]
    return float((p * modelo["t"]).sum()) / fim if fim else 0.0


def somas_da_janela(regiao, h, l):
    r = regiao.astype(np.float64)
    soma = cv2.boxFilter(r, -1, (l, h), normalize=False)[h // 2:, l // 2:]
    quad = cv2.boxFilter(r * r, -1, (l, h), normalize=False)[h // 2:, l // 2:]
    return soma, quad


def correlacoes(regiao, modelo, folga):
    h, l = modelo["t"].shape
    n = 2 * folga + 1
    num = cv2.matchTemplate(regiao.astype(np.float32), modelo["t"], cv2.TM_CCORR)[:n, :n]
    soma, quad = somas_da_janela(regiao, h, l)
    energia = np.maximum(quad[:n, :n] - soma[:n, :n] ** 2 / (h * l), 0.0)
    fim = np.sqrt(energia) * modelo["norma"]
    return np.where(fim > 0, num / np.where(fim > 0, fim, 1.0), 0.0)


def procurar(y, objeto, modelo):
    lim = LIMITES["cursor"]
    a, b = objeto
    h0, l0, h1, l1 = modelo["miolo"]
    if not 0.75 * (h1 - h0) <= a.stop - a.start <= 1.4 * (h1 - h0) or not 0.75 * (l1 - l0) <= b.stop - b.start <= 1.4 * (l1 - l0):
        return 0.0
    folga = lim["folga_px"]
    h, l = modelo["t"].shape
    topo, esquerda = a.start - h0 - folga, b.start - l0 - folga
    if topo < 0 or esquerda < 0 or topo + h + 2 * folga > y.shape[0] or esquerda + l + 2 * folga > y.shape[1]:
        return max(correlacao(y, modelo, topo + folga + dy, esquerda + folga + dx) for dy in range(-folga, folga + 1) for dx in range(-folga, folga + 1))
    return max(0.0, float(correlacoes(y[topo:topo + h + 2 * folga, esquerda:esquerda + l + 2 * folga], modelo, folga).max()))


def achar_seta(y):
    lim = LIMITES["cursor"]
    _, caixas = morfologia.objetos(y >= lim["brilho_do_miolo"], morfologia.OITO)
    melhor = (0.0, None)
    for objeto in caixas:
        for modelo in MODELOS:
            nota = procurar(y, objeto, modelo)
            if nota > melhor[0]:
                melhor = (nota, [objeto[1].start, objeto[0].start, objeto[1].stop, objeto[0].stop])
    return melhor if melhor[0] >= lim["correlacao"] else (melhor[0], None)


def trechos_da_seta(setas, taxa):
    achados, ini, fim = [], None, None
    for k, _ in setas:
        if ini is not None and k - fim <= LIMITES["cursor"]["lacuna_quadros"] + 1:
            fim = k
            continue
        if ini is not None:
            achados.append((ini, fim))
        ini = fim = k
    if ini is not None:
        achados.append((ini, fim))
    return [(a / taxa, (b + 1) / taxa) for a, b in achados]


def conferir_cursor(c, varredura):
    nome = "cursor-no-mapa: o cursor do mouse não aparece no mapa"
    setas = varredura["setas"]
    if not varredura["de_mapa"]:
        c.rel.sem_medida("revelacao", nome, "nenhum quadro de mapa no vídeo")
        return
    problemas = []
    if len(setas) > LIMITES["cursor"]["quadros_nenhum"]:
        segundos = len(setas) / varredura["taxa"]
        problemas = [f"{mmss(a)}–{mmss(b)}: a seta do mouse está no mapa" for a, b in trechos_da_seta(setas, varredura["taxa"])]
        problemas.insert(0, f"a seta aparece em {len(setas)} de {varredura['de_mapa']} quadros de mapa ({segundos:.1f} s) e o limite é {LIMITES['cursor']['quadros_nenhum']} quadros")
    c.rel.trava("revelacao", nome, problemas, f"nenhuma seta em {varredura['de_mapa']} quadros de mapa")
