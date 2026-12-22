import cv2
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.cursor import tirar_cursor
from scripts.video.montar.geo import destino


def regiao(caixa, alcance, quadro):
    x0, y0 = caixa[0], caixa[1]
    return [max(0, x0 - alcance[0]), max(0, y0 - alcance[1]), quadro.largura, quadro.altura]


cv2.setNumThreads(1)
CRUZ = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
ZERO = dict(borderType=cv2.BORDER_CONSTANT, borderValue=0)


def _vezes(mascara, vezes):
    return vezes if vezes >= 1 else sum(mascara.shape)


def _dilatar(mascara, vezes):
    return cv2.dilate(mascara.view(np.uint8), CRUZ, iterations=_vezes(mascara, vezes), **ZERO).view(bool)


def _abrir(mascara, vezes):
    return _dilatar(cv2.erode(mascara.view(np.uint8), CRUZ, iterations=_vezes(mascara, vezes), **ZERO).view(bool), vezes)


def _rotular(mascara):
    n, rot, estat, _ = cv2.connectedComponentsWithStats(mascara.view(np.uint8), connectivity=4)
    return n - 1, rot, estat[:, cv2.CC_STAT_AREA]


def _tocando(meio, caixa, folga=0):
    n, rot, _ = _rotular(meio)
    if not n:
        return meio
    x0, y0, x1, y1 = caixa
    fica = np.zeros(n + 1, bool)
    fica[rot[max(0, y0 - folga):y1 + folga, max(0, x0 - folga):x1 + folga].ravel()] = True
    fica[0] = False
    return fica[rot]


def _borda_fraca(diferenca, firme, m):
    if m.alcance_do_cabelo < 1:
        raise ErroDeMontagem(f"mapa.alcance_do_cabelo {m.alcance_do_cabelo} nao serve: com 0 a dilatacao nao para e a borda fraca pega o quadro todo; use 1 ou mais")
    perto = _dilatar(firme, m.alcance_do_cabelo)
    return perto & (diferenca > m.limiar_baixo)


def _de_ui(rec):
    c = rec[::2, ::2].astype(np.int16)
    mx, mn = c.max(axis=2), c.min(axis=2)
    pele = (c[..., 0] - c[..., 2]) > 30
    return _dilatar(((mx - mn < 30) & (mx > 45) | (c[..., 2] - c[..., 0] > 30)) & ~pele, 2)


def _apagar(img, retangulos, regiao, ui):
    for x0, y0, x1, y1 in retangulos:
        fatia = (slice(max(0, (y0 - regiao[1]) // 2), max(0, (y1 - regiao[1] + 1) // 2)), slice(max(0, (x0 - regiao[0]) // 2), max(0, (x1 - regiao[0] + 1) // 2)))
        img[fatia][ui[fatia]] = 0
    return img


def mascara(rec, ref, m, apagar=((), (), (0, 0))):
    placa, caixa = ref
    sem_ui, sem_aviso, regiao = apagar
    ui = _de_ui(rec) if sem_ui or sem_aviso else None
    diferenca = _apagar(np.abs(rec[::2, ::2].astype(np.int16) - placa).max(axis=2), sem_ui, regiao, ui)
    meio = _abrir(diferenca > m.limiar, m.abrir)
    n, rot, areas = _rotular(meio)
    if n:
        areas = areas * 4
        areas[0] = 0
        meio = areas[rot] >= m.area_minima
    x0, y0, x1, y1 = [v // 2 for v in caixa]
    meio[y0:y1, x0:x1] = True
    meio = _tocando(meio, (x0, y0, x1, y1), m.alcance_da_mao)
    meio = _tocando(meio | _borda_fraca(diferenca, meio, m), (x0, y0, x1, y1), m.alcance_da_mao)
    meio = _dilatar(meio, m.engordar)
    pequena = Image.fromarray(meio.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(m.pena / 2))
    pequena = Image.fromarray(_apagar(np.asarray(pequena).copy(), sem_aviso, regiao, ui))
    return pequena.resize((rec.shape[1], rec.shape[0]), Image.BILINEAR)


def _dentro_da_caixa(meio, caixa, original):
    if original is None:
        return meio
    rot, n = ndimage.label(meio)
    if not n:
        return meio
    x0, y0 = caixa[0], caixa[1]
    ox0, oy0 = max(0, original[0] - x0), max(0, original[1] - y0)
    ox1, oy1 = min(meio.shape[1], original[2] - x0), min(meio.shape[0], original[3] - y0)
    fica = np.unique(rot[oy0:oy1, ox0:ox1])
    return np.isin(rot, fica[fica > 0])


def silhueta(rec, caixa, m, original=None):
    x0, y0, x1, y1 = caixa
    reg = rec[y0:y1, x0:x1].astype(np.int16)
    borda = np.concatenate([reg[:6].reshape(-1, 3), reg[:, :6].reshape(-1, 3), reg[:, -6:].reshape(-1, 3)])
    meio = np.abs(reg - np.median(borda, axis=0)).max(axis=2) > m.silhueta_limiar
    meio = ndimage.binary_opening(meio, iterations=2)
    meio = _dentro_da_caixa(meio, caixa, original)
    meio = ndimage.binary_closing(np.pad(meio, m.silhueta_fecho + 1), iterations=m.silhueta_fecho)[m.silhueta_fecho + 1:-m.silhueta_fecho - 1, m.silhueta_fecho + 1:-m.silhueta_fecho - 1]
    rot, n = ndimage.label(meio)
    if not n:
        return None
    areas = ndimage.sum(meio, rot, range(1, n + 1))
    meio = ndimage.binary_fill_holes(rot == 1 + int(np.argmax(areas)))
    return meio if meio.mean() >= m.silhueta_minima else None


def _estavel(s, anterior, m):
    if s is None or (anterior is not None and abs(float(s.mean()) - float(anterior.mean())) > m.silhueta_salto * float(anterior.mean())):
        return anterior
    return s


def _mascara_cheia(s, rec, caixa, m):
    cheia = np.zeros(rec.shape[:2], dtype=np.uint8)
    if s is not None:
        cheia[caixa[1]:caixa[3], caixa[0]:caixa[2]] = s.astype(np.uint8) * 255
    return Image.fromarray(cheia).filter(ImageFilter.GaussianBlur(m.pena * 0.6))


def mascara_da_silhueta(rec, caixa, m, anterior):
    s = _estavel(silhueta(rec, caixa, m), anterior, m)
    return _mascara_cheia(s, rec, caixa, m), s


def caixa_da_silhueta(caixa, m, largura):
    x0, y0, x1, y1 = caixa
    return [max(0, x0 - m.silhueta_folga_lado), max(0, y0 - m.silhueta_folga_cima), min(largura, x1 + m.silhueta_folga_lado), y1]


class Dono:
    def sobre_mapa(self, com_mapa, original=None):
        self.so_a_silhueta = com_mapa and self.m.silhueta
        self.original = [original[0] - self.r[0], original[1] - self.r[1], original[2] - self.r[0], original[3] - self.r[1]] if original else None
        return self

    def __init__(self, pd, ref, zoom, apagar=((), ())):
        placa, caixa = ref
        self.so_a_silhueta, self.ultima, self.original = False, None, None
        self.m, q = pd.mapa, pd.quadro
        self.sem_ui, self.sem_aviso = apagar
        self.r = rx0, ry0, rx1, ry1 = regiao(caixa, self.m.alcance, q)
        self.placa = placa[ry0:ry1:2, rx0:rx1:2].astype(np.int16)
        self.caixa = [caixa[0] - rx0, caixa[1] - ry0, caixa[2] - rx0, caixa[3] - ry0]
        self.tamanho, self.onde = None, (rx0, ry0)
        if zoom != 1.0:
            X0, Y0, X1, Y1 = destino(caixa, zoom, q.largura)
            zx, zy = (X1 - X0) / (caixa[2] - caixa[0]), (Y1 - Y0) / (caixa[3] - caixa[1])
            self.tamanho = (round((rx1 - rx0) * zx), round((ry1 - ry0) * zy))
            self.onde = (round(X0 - (caixa[0] - rx0) * zx), round(Y1 - (caixa[3] - ry0) * zy))

    def camada(self, quadro):
        rx0, ry0, rx1, ry1 = self.r
        rec, _ = tirar_cursor(quadro[ry0:ry1, rx0:rx1], self.m.fundo, self.m.cursor)
        im = Image.fromarray(rec)
        if self.so_a_silhueta:
            s = _estavel(silhueta(rec, self.caixa, self.m, self.original), self.ultima, self.m)
            masc, self.ultima = _mascara_cheia(s, rec, self.caixa, self.m), s
        else:
            masc = mascara(rec, (self.placa, self.caixa), self.m, (self.sem_ui, self.sem_aviso, self.r[:2]))
        if not self.tamanho:
            return im, masc, self.onde
        return im.resize(self.tamanho, Image.LANCZOS), masc.resize(self.tamanho, Image.BILINEAR), self.onde
