import numpy as np


def molde(forma):
    linhas = [list(linha) for linha in forma]
    return np.array([[c == "#" for c in linha] for linha in linhas]), np.array([[c == "." for c in linha] for linha in linhas])


def _votos(pontos, pedaco, tamanho):
    alto, largo = tamanho
    ys, xs = pontos
    dy, dx = np.nonzero(pedaco)
    y, x = ys[:, None] - dy[None, :], xs[:, None] - dx[None, :]
    dentro = (y >= 0) & (x >= 0) & (y < alto) & (x < largo)
    return np.bincount(y[dentro] * largo + x[dentro], minlength=alto * largo).reshape(alto, largo)


def achar_cursor(img, cur):
    claro, escuro = molde(cur.forma)
    h, w = claro.shape
    tamanho = (img.shape[0] - h + 1, img.shape[1] - w + 1)
    pontos = np.nonzero((img[:, :, 0] >= cur.claro) & (img[:, :, 1] >= cur.claro) & (img[:, :, 2] >= cur.claro))
    if not len(pontos[0]) or min(tamanho) < 1:
        return []
    acertos = _votos(pontos, claro, tamanho) >= cur.acerto * claro.sum()
    enganos = _votos(pontos, escuro, tamanho) <= cur.engano * escuro.sum()
    ys, xs = np.nonzero(acertos & enganos)
    return [[int(x), int(y), int(x) + w, int(y) + h] for y, x in zip(ys, xs)]


def tirar_cursor(img, fundo, cur):
    caixas = achar_cursor(img, cur)
    out = img.copy() if caixas else img
    for x0, y0, x1, y1 in caixas:
        out[max(0, y0 - cur.margem):y1 + cur.margem, max(0, x0 - cur.margem):x1 + cur.margem] = fundo
    return out, caixas
