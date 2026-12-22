import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.cursor import tirar_cursor
from scripts.video.montar.geo import destino


def regiao(caixa, alcance, quadro):
    x0, y0 = caixa[0], caixa[1]
    return [max(0, x0 - alcance[0]), max(0, y0 - alcance[1]), quadro.largura, quadro.altura]


def _tocando(meio, caixa, folga=0):
    rot, n = ndimage.label(meio)
    if not n:
        return meio
    x0, y0, x1, y1 = caixa
    dentro = np.unique(rot[max(0, y0 - folga):y1 + folga, max(0, x0 - folga):x1 + folga])
    return np.isin(rot, dentro[dentro > 0])


def _borda_fraca(diferenca, firme, m):
    if m.alcance_do_cabelo < 1:
        raise ErroDeMontagem(f"mapa.alcance_do_cabelo {m.alcance_do_cabelo} nao serve: com 0 a dilatacao nao para e a borda fraca pega o quadro todo; use 1 ou mais")
    perto = ndimage.binary_dilation(firme, iterations=m.alcance_do_cabelo)
    return perto & (diferenca > m.limiar_baixo)


def mascara(rec, placa, caixa, m):
    diferenca = np.abs(rec[::2, ::2].astype(np.int16) - placa).max(axis=2)
    meio = ndimage.binary_opening(diferenca > m.limiar, iterations=m.abrir)
    rot, n = ndimage.label(meio)
    if n:
        areas = np.bincount(rot.ravel(), minlength=n + 1) * 4
        areas[0] = 0
        meio = areas[rot] >= m.area_minima
    x0, y0, x1, y1 = [v // 2 for v in caixa]
    meio[y0:y1, x0:x1] = True
    meio = _tocando(meio, (x0, y0, x1, y1), m.alcance_da_mao)
    meio = _tocando(meio | _borda_fraca(diferenca, meio, m), (x0, y0, x1, y1), m.alcance_da_mao)
    meio = ndimage.binary_dilation(meio, iterations=m.engordar)
    pequena = Image.fromarray(meio.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(m.pena / 2))
    return pequena.resize((rec.shape[1], rec.shape[0]), Image.BILINEAR)


def silhueta(rec, caixa, m):
    x0, y0, x1, y1 = caixa
    reg = rec[y0:y1, x0:x1].astype(np.int16)
    borda = np.concatenate([reg[:6].reshape(-1, 3), reg[:, :6].reshape(-1, 3), reg[:, -6:].reshape(-1, 3)])
    meio = np.abs(reg - np.median(borda, axis=0)).max(axis=2) > m.silhueta_limiar
    meio = ndimage.binary_opening(meio, iterations=2)
    meio = ndimage.binary_closing(np.pad(meio, m.silhueta_fecho + 1), iterations=m.silhueta_fecho)[m.silhueta_fecho + 1:-m.silhueta_fecho - 1, m.silhueta_fecho + 1:-m.silhueta_fecho - 1]
    rot, n = ndimage.label(meio)
    if not n:
        return None
    areas = ndimage.sum(meio, rot, range(1, n + 1))
    meio = ndimage.binary_fill_holes(rot == 1 + int(np.argmax(areas)))
    return meio if meio.mean() >= m.silhueta_minima else None


def mascara_da_silhueta(rec, caixa, m, anterior):
    s = silhueta(rec, caixa, m)
    if s is None or (anterior is not None and abs(float(s.mean()) - float(anterior.mean())) > m.silhueta_salto * float(anterior.mean())):
        s = anterior
    cheia = np.zeros(rec.shape[:2], dtype=np.uint8)
    if s is not None:
        cheia[caixa[1]:caixa[3], caixa[0]:caixa[2]] = s.astype(np.uint8) * 255
    return Image.fromarray(cheia).filter(ImageFilter.GaussianBlur(m.pena * 0.6)), s


def caixa_da_silhueta(caixa, m, largura):
    x0, y0, x1, y1 = caixa
    return [max(0, x0 - m.silhueta_folga_lado), max(0, y0 - m.silhueta_folga_cima), min(largura, x1 + m.silhueta_folga_lado), y1]


class Dono:
    def __init__(self, pd, placa, caixa, zoom, so_a_silhueta=False):
        self.so_a_silhueta, self.ultima = so_a_silhueta and pd.mapa.silhueta, None
        self.m, q = pd.mapa, pd.quadro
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
            masc, self.ultima = mascara_da_silhueta(rec, self.caixa, self.m, self.ultima)
        else:
            masc = mascara(rec, self.placa, self.caixa, self.m)
        if self.tamanho:
            im, masc = im.resize(self.tamanho, Image.LANCZOS), masc.resize(self.tamanho, Image.BILINEAR)
        return im, masc, self.onde
