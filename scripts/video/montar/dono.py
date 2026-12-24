import math

import cv2
import numpy as np
from PIL import Image, ImageFilter

from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.cursor import tirar_cursor
from scripts.video.montar.geo import destino


def regiao(caixa, alcance, quadro):
    x0, y0 = caixa[0], caixa[1]
    return [max(0, x0 - alcance[0]), max(0, y0 - alcance[1]), quadro.largura, quadro.altura]


cv2.setNumThreads(1)
BORDA_DA_SILHUETA, ABRIR_DA_SILHUETA = 6, 2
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
    u8 = meio.view(np.uint8) if meio.dtype == bool else meio
    n, rot, _, _ = cv2.connectedComponentsWithStats(u8, connectivity=4)
    if n <= 1:
        return meio
    x0, y0 = caixa[0], caixa[1]
    ox0, oy0 = max(0, original[0] - x0), max(0, original[1] - y0)
    ox1, oy1 = min(u8.shape[1], original[2] - x0), min(u8.shape[0], original[3] - y0)
    fica = np.zeros(n, bool)
    fica[rot[oy0:oy1, ox0:ox1].ravel()] = True
    fica[0] = False
    return fica[rot]


def _fora_da_faixa(reg, med, limiar):
    lo, hi = np.empty(3, np.int32), np.empty(3, np.int32)
    for c in range(3):
        lo[c], hi[c] = int(math.ceil(med[c] - limiar)), int(math.floor(med[c] + limiar))
        while lo[c] > 0 and abs((lo[c] - 1) - med[c]) <= limiar:
            lo[c] -= 1
        while lo[c] <= 255 and abs(lo[c] - med[c]) > limiar:
            lo[c] += 1
        while hi[c] < 255 and abs((hi[c] + 1) - med[c]) <= limiar:
            hi[c] += 1
        while hi[c] >= 0 and abs(hi[c] - med[c]) > limiar:
            hi[c] -= 1
    if np.any(lo > hi) or np.any(lo > 255) or np.any(hi < 0):
        return np.ones(reg.shape[:2], np.uint8)
    dentro = cv2.inRange(reg, np.clip(lo, 0, 255).astype(np.uint8), np.clip(hi, 0, 255).astype(np.uint8))
    return (dentro == 0).view(np.uint8)


def _fechar(meio_u8, k):
    if k < 1:
        return np.zeros_like(meio_u8)
    pad = cv2.copyMakeBorder(meio_u8, k + 1, k + 1, k + 1, k + 1, cv2.BORDER_CONSTANT, value=0)
    pad = cv2.erode(cv2.dilate(pad, CRUZ, iterations=k, **ZERO), CRUZ, iterations=k, **ZERO)
    return pad[k + 1:-k - 1, k + 1:-k - 1]


def _preencher_buracos(comp_u8):
    h, w = comp_u8.shape
    pad = np.zeros((h + 2, w + 2), np.uint8)
    pad[1:-1, 1:-1] = comp_u8
    cv2.floodFill(pad, None, (0, 0), 2)
    return pad[1:-1, 1:-1] != 2


def _borda(reg, m):
    b = getattr(m, "silhueta_borda", BORDA_DA_SILHUETA)
    return np.concatenate([reg[:b].reshape(-1, 3), reg[:, :b].reshape(-1, 3), reg[:, -b:].reshape(-1, 3)])


def silhueta(rec, caixa, m, original=None):
    x0, y0, x1, y1 = caixa
    reg = rec[y0:y1, x0:x1]
    vezes = getattr(m, "silhueta_abrir", ABRIR_DA_SILHUETA)
    meio_u8 = _fora_da_faixa(reg, np.median(_borda(reg, m), axis=0), m.silhueta_limiar)
    meio_u8 = _dilatar(cv2.erode(meio_u8, CRUZ, iterations=vezes, **ZERO).view(bool), vezes).view(np.uint8)
    meio_u8 = _dentro_da_caixa(meio_u8.view(bool), caixa, original).view(np.uint8)
    meio_u8 = _fechar(meio_u8, m.silhueta_fecho)
    n, rot, estat, _ = cv2.connectedComponentsWithStats(meio_u8, connectivity=4)
    if n <= 1:
        return None
    maior = 1 + int(np.argmax(estat[1:, cv2.CC_STAT_AREA]))
    meio = _preencher_buracos((rot == maior).astype(np.uint8))
    return meio if meio.mean() >= m.silhueta_minima else None


def _de_pele(reg):
    c = reg.astype(np.int16)
    return (c[..., 0] - c[..., 2] > 30) & (c[..., 0] > c[..., 1]) & (c[..., 0] > 60)


DENTRO_DO_CORPO = 0.9


def maos_soltas(reg, corpo, m, antes=False):
    lado = math.sqrt(m.silhueta_mao)
    miolo = cv2.erode(_de_pele(reg).view(np.uint8), CRUZ, iterations=max(1, round(lado / 8)), **ZERO)
    limite = m.silhueta_mao / (4 if antes else 2)
    n, rot, estat, _ = cv2.connectedComponentsWithStats(miolo, connectivity=4)
    dentro = np.bincount(rot[corpo], minlength=n)
    no_corpo = {i for i in range(1, n) if dentro[i] >= DENTRO_DO_CORPO * estat[i, cv2.CC_STAT_AREA]}
    sementes = np.isin(rot, [i for i in range(1, n) if estat[i, cv2.CC_STAT_AREA] >= limite and i not in no_corpo])
    if not sementes.any():
        return None
    meio = _dilatar(sementes, max(2, round(lado / 4))) & _fora_da_faixa(reg, np.median(_borda(reg, m), axis=0), m.silhueta_limiar).view(bool)
    return _preencher_buracos(_fechar(meio.astype(np.uint8), max(1, round(lado / 8))).astype(np.uint8))


def _pele_da_mao(reg, lado):
    pele = _de_pele(reg)
    miolo = cv2.erode(pele.view(np.uint8), CRUZ, iterations=max(1, round(lado / 8)), **ZERO).view(bool)
    n, rot, _ = _rotular(pele)
    grande = np.zeros(n + 1, bool)
    grande[rot[miolo]] = True
    cheia = _dilatar(grande[rot], max(1, round(lado / 14))).astype(np.uint8)
    return _preencher_buracos(_fechar(cheia, max(1, round(lado / 8))).astype(np.uint8))


def _corpo_sem_as_barras(forma, original, barras, margem):
    x0, _, x1, _ = original
    corpo = np.zeros(forma, bool)
    corpo[:, max(0, x0 - margem):max(0, x1 + margem)] = True
    for a, b, c, d in barras:
        corpo[max(0, b):max(0, d), 0 if c < (x0 + x1) / 2 else a:max(0, c)] = False
    return corpo


def _estavel(s, anterior, m):
    if s is None or (anterior is not None and abs(float(s.mean()) - float(anterior.mean())) > m.silhueta_salto * float(anterior.mean())):
        return anterior
    return s


def _mascara_cheia(s, rec, caixa, m):
    cheia = np.zeros(rec.shape[:2], dtype=np.uint8)
    if s is None:
        return Image.fromarray(cheia)
    raio = m.pena * 0.6
    margem = max(1, int(math.ceil(raio * 3)) + 2)
    h, w = rec.shape[:2]
    x0, y0, x1, y1 = caixa
    bx0, by0, bx1, by1 = max(0, x0 - margem), max(0, y0 - margem), min(w, x1 + margem), min(h, y1 + margem)
    roi = np.zeros((by1 - by0, bx1 - bx0), dtype=np.uint8)
    roi[y0 - by0:y1 - by0, x0 - bx0:x1 - bx0] = s.view(np.uint8) * 255
    cheia[by0:by1, bx0:bx1] = np.asarray(Image.fromarray(roi).filter(ImageFilter.GaussianBlur(raio)))
    return Image.fromarray(cheia)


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
        self.so_a_silhueta, self.ultima, self.original, self.com_mao = False, None, None, False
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

    def _na_caixa(self, c):
        x, y = self.caixa[:2]
        return [c[0] - x, c[1] - y, c[2] - x, c[3] - y]

    def _com_as_maos(self, s, rec):
        if s is None or not getattr(self.m, "silhueta_mao", 0):
            return s
        x0, y0, x1, y1 = self.caixa
        reg, lado = rec[y0:y1, x0:x1], round(math.sqrt(self.m.silhueta_mao))
        maos = maos_soltas(reg, s, self.m, self.com_mao)
        self.com_mao = maos is not None
        s = s if maos is None else s | maos
        if not self.original:
            return s
        rx, ry = self.r[:2]
        barras = [self._na_caixa([a - rx, b - ry, c - rx, d - ry]) for a, b, c, d in getattr(self.m, "sem_aviso", ())]
        margem = getattr(self.m, "silhueta_margem", 0) or lado * 3 // 2
        return s & (_corpo_sem_as_barras(s.shape, self._na_caixa(self.original), barras, margem) | _pele_da_mao(reg, lado))

    def camada(self, quadro):
        rx0, ry0, rx1, ry1 = self.r
        rec, _ = tirar_cursor(quadro[ry0:ry1, rx0:rx1], self.m.fundo, self.m.cursor)
        im = Image.fromarray(rec)
        if self.so_a_silhueta:
            s = _estavel(silhueta(rec, self.caixa, self.m, self.original), self.ultima, self.m)
            masc, self.ultima = _mascara_cheia(self._com_as_maos(s, rec), rec, self.caixa, self.m), s
        else:
            masc = mascara(rec, (self.placa, self.caixa), self.m, (self.sem_ui, self.sem_aviso, self.r[:2]))
        if not self.tamanho:
            return im, masc, self.onde
        return im.resize(self.tamanho, Image.LANCZOS), masc.resize(self.tamanho, Image.BILINEAR), self.onde
