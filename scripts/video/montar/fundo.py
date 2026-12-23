from functools import lru_cache

import cv2
import numpy as np
from PIL import Image


@lru_cache(maxsize=8)
def _liso(forma, cor):
    liso = np.full(forma, cor, dtype=np.uint8)
    liso.flags.writeable = False
    return liso


def no_fundo(a, fundo, folga):
    if a.dtype != np.uint8 or a.ndim != 3 or a.shape[2] != 3:
        perto = (np.abs(a[..., :3].astype(np.int16) - np.asarray(fundo, dtype=np.int16)) <= folga).all(axis=2)
        out = a.copy()
        out[..., :3][perto] = fundo
        return out
    f = np.asarray(fundo, dtype=np.int16)
    perto = cv2.inRange(np.ascontiguousarray(a), np.clip(f - folga, 0, 255).astype(np.uint8), np.clip(f + folga, 0, 255).astype(np.uint8))
    out = a.copy()
    cv2.copyTo(_liso(a.shape, tuple(int(v) for v in f)), perto, out)
    return out


def imagem_no_fundo(im, fundo, folga):
    modo = "RGBA" if im.mode == "RGBA" else "RGB"
    return Image.fromarray(no_fundo(np.asarray(im.convert(modo)), fundo, folga), modo)


def fundo_do_mapa(pd):
    return list(pd.mapa.fundo)
