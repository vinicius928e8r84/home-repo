import itertools
import math
from functools import lru_cache

import cv2
import numpy as np


def molde(forma):
    linhas = [list(linha) for linha in forma]
    return np.array([[c == "#" for c in linha] for linha in linhas]), np.array([[c == "." for c in linha] for linha in linhas])


@lru_cache(maxsize=8)
def _receita(forma):
    claro, escuro = molde(forma)
    return claro, escuro, _maior_retangulo(claro), _maior_retangulo(escuro)


def _maior_retangulo(mascara):
    h, w = mascara.shape
    cheios = ((y0, x0, y1, x1) for y0, y1 in itertools.combinations(range(h + 1), 2) for x0, x1 in itertools.combinations(range(w + 1), 2) if mascara[y0:y1, x0:x1].all())
    return max(cheios, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=(0, 0, 0, 0))


def _contar(soma, ret, tamanho):
    y0, x0, y1, x1 = ret
    alto, largo = tamanho
    canto = [soma[y:y + alto, x:x + largo] for y, x in ((y1, x1), (y0, x1), (y1, x0), (y0, x0))]
    return cv2.add(cv2.subtract(canto[0], canto[1]), cv2.subtract(canto[3], canto[2]))


def _candidatos(brilho, receita, minimo, maximo):
    claro, _, ret_claro, ret_escuro = receita
    h, w = claro.shape
    tamanho = brilho.shape[0] - h + 1, brilho.shape[1] - w + 1
    soma = cv2.integral(brilho)
    area = (ret_claro[2] - ret_claro[0]) * (ret_claro[3] - ret_claro[1])
    pode = _contar(soma, ret_claro, tamanho) >= math.ceil(minimo - 1e-6) - (int(claro.sum()) - area)
    pode &= _contar(soma, ret_escuro, tamanho) <= math.floor(maximo + 1e-6)
    return np.divmod(np.flatnonzero(pode), tamanho[1])


def _somar(brilho, onde, mascara):
    dy, dx = np.nonzero(mascara)
    return brilho[onde[0][:, None] + dy, onde[1][:, None] + dx].sum(axis=1, dtype=np.int64)


def _claros(img, limite):
    if img.strides[2] == 0:
        return cv2.inRange(img[..., 0], limite, 255)
    return cv2.inRange(np.ascontiguousarray(img), (limite,) * 3, (255,) * 3)


def achar_cursor(img, cur):
    receita = _receita(tuple("".join(linha) for linha in cur.forma))
    claro, escuro = receita[:2]
    h, w = claro.shape
    if img.shape[0] < h or img.shape[1] < w or cur.claro > 255:
        return []
    brilho = _claros(img, cur.claro) & 1
    minimo, maximo = cur.acerto * claro.sum(), cur.engano * escuro.sum()
    ys, xs = _candidatos(brilho, receita, minimo, maximo)
    fica = _somar(brilho, (ys, xs), claro) >= minimo
    ys, xs = ys[fica], xs[fica]
    fica = _somar(brilho, (ys, xs), escuro) <= maximo
    return [[int(x), int(y), int(x) + w, int(y) + h] for y, x in zip(ys[fica], xs[fica])]


def tirar_cursor(img, fundo, cur):
    caixas = achar_cursor(img, cur)
    out = img.copy() if caixas else img
    for x0, y0, x1, y1 in caixas:
        out[max(0, y0 - cur.margem):y1 + cur.margem, max(0, x0 - cur.margem):x1 + cur.margem] = fundo
    return out, caixas
