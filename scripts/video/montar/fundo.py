import numpy as np
from PIL import Image


def no_fundo(a, fundo, folga):
    perto = (np.abs(a[..., :3].astype(np.int16) - np.asarray(fundo, dtype=np.int16)) <= folga).all(axis=2)
    out = a.copy()
    out[..., :3][perto] = fundo
    return out


def imagem_no_fundo(im, fundo, folga):
    modo = "RGBA" if im.mode == "RGBA" else "RGB"
    return Image.fromarray(no_fundo(np.asarray(im.convert(modo)), fundo, folga), modo)


def fundo_do_mapa(pd):
    return list(pd.mapa.fundo)
