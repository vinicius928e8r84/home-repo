import cv2
import numpy as np

THREADS_DO_OPENCV = 2
cv2.setNumThreads(THREADS_DO_OPENCV)

QUATRO = 4
OITO = 8


def bits(mascara):
    return np.ascontiguousarray(mascara, dtype=np.uint8)


def nucleo(forma):
    return np.ones(tuple(forma), np.uint8)


def erodir(mascara, forma):
    return cv2.erode(bits(mascara), nucleo(forma), borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)


def dilatar(mascara, forma):
    return cv2.dilate(bits(mascara), nucleo(forma), borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)


def abrir(mascara, forma):
    return dilatar(erodir(mascara, forma), forma)


def fechar(mascara, forma):
    return erodir(dilatar(mascara, forma), forma)


def rotular(mascara, ligacao):
    n, rot = cv2.connectedComponents(bits(mascara), connectivity=ligacao)
    return rot, n - 1


def objetos(mascara, ligacao):
    n, rot, estat, _ = cv2.connectedComponentsWithStats(bits(mascara), connectivity=ligacao)
    posicoes = np.flatnonzero(rot)
    _, primeiro = np.unique(rot.ravel()[posicoes], return_index=True)
    ordem = np.argsort(posicoes[primeiro]) + 1
    novo = np.zeros(n, np.int32)
    novo[ordem] = np.arange(1, n)
    estat = estat[np.r_[0, ordem]]
    return novo[rot], [(slice(int(y), int(y + h)), slice(int(x), int(x + w))) for x, y, w, h in estat[1:, :4]]


def caixas(mascara, ligacao):
    n, rot, estat, _ = cv2.connectedComponentsWithStats(bits(mascara), connectivity=ligacao)
    if n < 2:
        return []
    achadas = []
    for i in range(1, n):
        x, y, w, h = (int(v) for v in estat[i, :4])
        primeiro = x + int(np.argmax(rot[y, x:x + w] == i))
        achadas.append((y, primeiro, slice(y, y + h), slice(x, x + w)))
    return [(a, b) for _, _, a, b in sorted(achadas, key=lambda t: t[:2])]


def lisos(s):
    cheio = np.pad(s, 1, mode="symmetric")
    h, l = s.shape
    liso = np.ones(s.shape, bool)
    for dy in range(3):
        for dx in range(3):
            if dy != 1 or dx != 1:
                liso &= cheio[dy:dy + h, dx:dx + l] == s
    return liso
