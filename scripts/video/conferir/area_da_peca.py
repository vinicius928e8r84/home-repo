import functools
import math

import numpy as np

from scripts.video.conferir.base import FF, LIMITES, ErroDeConferencia, mmss, rodar
from scripts.video.montar import desenho
from scripts.video.montar.base import ErroDeMontagem

LARGURA, ALTURA = 1920, 1080
TELA_TODA = (0, 0, LARGURA, ALTURA)


@functools.lru_cache(maxsize=64)
def quadros_do_arquivo(video, antes_ms, depois_ms):
    cmd = FF + ["-ss", f"{antes_ms / 1000:.3f}", "-t", f"{(depois_ms - antes_ms) / 1000 + 0.05:.3f}", "-i", video, "-an",
                "-vf", f"scale={LARGURA}:{ALTURA}:flags=area", "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    dados = rodar(cmd, capture_output=True).stdout
    tamanho = LARGURA * ALTURA
    n = len(dados) // tamanho
    if n < 1:
        raise ErroDeConferencia(f"não consegui ler os quadros de {mmss(antes_ms / 1000)} a {mmss(depois_ms / 1000)} de {video}")
    return tuple(np.frombuffer(dados[i * tamanho:(i + 1) * tamanho], np.uint8).reshape(ALTURA, LARGURA) for i in (0, n - 1))


def par_de_quadros(video, antes, depois):
    return quadros_do_arquivo(str(video), round(max(antes, 0.0) * 1000), round(max(depois, antes) * 1000))


def tamanho_do_desenho(d, raiz):
    if "largura" in d and "altura" in d:
        return d["largura"], d["altura"]
    return desenho.imagem_de(d, raiz).size


def caixa_do_elemento(raiz, e):
    try:
        w, h = tamanho_do_desenho(e["d"], raiz)
    except (ErroDeMontagem, OSError, KeyError, ValueError, TypeError):
        return None
    x, y = (e["x"] - w / 2, e["y"] - h / 2) if e["centro"] else (e["x"], e["y"])
    m = LIMITES["animacao"]["margem_px"]
    return max(0, int(x - m)), max(0, int(y - m)), min(LARGURA, int(x + w + m)), min(ALTURA, int(y + h + m))


def fracao_que_mudou(video, caixa, antes, depois):
    nivel = LIMITES["animacao"]["nivel"]
    x0, y0, x1, y1 = caixa
    primeiro, ultimo = par_de_quadros(video, antes, depois)
    a = primeiro[y0:y1, x0:x1].astype(np.int16)
    b = ultimo[y0:y1, x0:x1].astype(np.int16)
    return float((np.abs(a - b) >= nivel).mean()) if a.size else 0.0


def elemento_mudou(video, raiz, peca, e):
    lim = LIMITES["animacao"]
    caixa = TELA_TODA if peca["painel"] else caixa_do_elemento(raiz, e["e"])
    if caixa is None:
        return False
    saida = e["fim"] if e["fim"] is not None else peca["b"]
    depois = max(e["t"] + 0.1, min(e["t"] + e["dur"] + lim["depois_s"], saida - 0.05))
    return fracao_que_mudou(video, caixa, e["t"] - lim["antes_s"], depois) >= lim["area_minima"]


def elementos_que_mudaram(video, raiz, peca):
    total = len(peca["els"])
    precisa = math.ceil(LIMITES["animacao"]["elementos_minimos"] * total)
    mudaram = 0
    for i, e in enumerate(peca["els"]):
        mudaram += elemento_mudou(video, raiz, peca, e)
        if mudaram >= precisa or mudaram + (total - i - 1) < precisa:
            break
    return mudaram, total
