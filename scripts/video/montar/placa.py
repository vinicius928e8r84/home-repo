import hashlib
import os
import threading

import numpy as np
from PIL import Image

from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.cursor import tirar_cursor
from scripts.video.montar.fundo import no_fundo
from scripts.video.montar.geo import pintar_de
from scripts.video.montar.imagem import abrir_rgb, fechar_rgb, ler_rgb


def mediana(quadros):
    return np.median(np.stack(quadros), axis=0).astype(np.uint8)


def _um_quadro(pd, video, t):
    proc = abrir_rgb(pd, video, t, 1)
    try:
        q = ler_rgb(proc, pd)
        return None if q is None else q.copy()
    finally:
        fechar_rgb(proc)


def _arquivo(P, t, n):
    f = P.fontes[t["fonte"]]
    chave = f"{f.video}|{t['inicio']:.3f}|{t['fim']:.3f}|{n}"
    return P.trab / "placas" / f"{hashlib.sha1(chave.encode()).hexdigest()[:16]}.png"


def placa(P, t):
    guardada = getattr(P, "_placa", None)
    if guardada and guardada[0] == t["i"]:
        return guardada[1]
    n = P.pd.mapa.quadros_da_placa
    arq = _arquivo(P, t, n)
    if arq.exists():
        pl = np.asarray(Image.open(arq).convert("RGB"))
    else:
        video = P.fontes[t["fonte"]].video
        horas = [t["inicio"] + (t["fim"] - t["inicio"]) * (i + 0.5) / n for i in range(n)]
        quadros = [q for q in (_um_quadro(P.pd, video, h) for h in horas) if q is not None]
        if not quadros:
            raise ErroDeMontagem(f"trecho {t['i'] + 1}: nao consegui ler quadros para a placa do mapa")
        pl = mediana(quadros)
        arq.parent.mkdir(parents=True, exist_ok=True)
        tmp = arq.with_name(f"{arq.stem}.{os.getpid()}.{threading.get_ident()}.tmp.png")
        Image.fromarray(pl).save(tmp)
        tmp.replace(arq)
    P._placa = (t["i"], pl)
    return pl


def limpar(pl, pd, pintar):
    m = pd.mapa
    fundo = list(m.fundo)
    limpa = pl.copy()
    for x0, y0, x1, y1 in pintar:
        limpa[y0:y1, x0:x1] = fundo
    limpa, cursores = tirar_cursor(limpa, fundo, m.cursor)
    return no_fundo(limpa, fundo, m.folga_do_fundo), cursores


def placa_limpa(P, t):
    guardada = getattr(P, "_placa_limpa", None)
    if guardada and guardada[0] == t["i"]:
        return guardada[1]
    limpa, _ = limpar(placa(P, t), P.pd, pintar_de(P, P.fontes[t["fonte"]].video))
    P._placa_limpa = (t["i"], limpa)
    return limpa
