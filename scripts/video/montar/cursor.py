import cv2
import numpy as np


def molde(forma):
    linhas = [list(linha) for linha in forma]
    return np.array([[c == "#" for c in linha] for linha in linhas]), np.array([[c == "." for c in linha] for linha in linhas])


def _votos(brilho, pedaco):
    return np.rint(cv2.matchTemplate(brilho, pedaco.astype(np.float32), cv2.TM_CCORR))


def achar_cursor(img, cur):
    claro, escuro = molde(cur.forma)
    h, w = claro.shape
    brilho = (img[:, :, 0] >= cur.claro) & (img[:, :, 1] >= cur.claro) & (img[:, :, 2] >= cur.claro)
    if img.shape[0] < h or img.shape[1] < w or not brilho.any():
        return []
    brilho = brilho.astype(np.float32)
    acertos = _votos(brilho, claro) >= cur.acerto * claro.sum()
    enganos = _votos(brilho, escuro) <= cur.engano * escuro.sum()
    ys, xs = np.nonzero(acertos & enganos)
    return [[int(x), int(y), int(x) + w, int(y) + h] for y, x in zip(ys, xs)]


def tirar_cursor(img, fundo, cur):
    caixas = achar_cursor(img, cur)
    out = img.copy() if caixas else img
    for x0, y0, x1, y1 in caixas:
        out[max(0, y0 - cur.margem):y1 + cur.margem, max(0, x0 - cur.margem):x1 + cur.margem] = fundo
    return out, caixas
