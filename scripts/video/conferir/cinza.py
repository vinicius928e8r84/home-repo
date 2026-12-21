import subprocess

import numpy as np

from scripts.video.conferir import decodificacao
from scripts.video.conferir.base import FF, ErroDeConferencia

LARGURA, ALTURA = 1920, 1080


def decodificar(video, taxa, inicio=0.0, duracao=None):
    ate = ["-ss", f"{inicio:.3f}"] if inicio > 0 else []
    ate += ["-t", f"{duracao:.3f}"] if duracao else []
    cmd = FF + ate + ["-i", str(video), "-an", "-vf", f"fps={taxa},scale={LARGURA}:{ALTURA}:flags=area", "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    tamanho = LARGURA * ALTURA
    lidos = 0
    try:
        while True:
            b = p.stdout.read(tamanho)
            if len(b) < tamanho:
                break
            yield lidos, np.frombuffer(b, np.uint8).reshape(ALTURA, LARGURA)
            lidos += 1
    finally:
        p.stdout.close()
        p.kill()
        p.wait()
    if not lidos:
        raise ErroDeConferencia(f"não consegui ler os quadros de {video}")


def quadros_em_cinza(video, taxa, inicio=0.0, pasta=""):
    if pasta and decodificacao.ligada():
        fluxo = decodificacao.Fluxo(decodificar, video, taxa, pasta, LARGURA, ALTURA)
        compartilhado = decodificacao.seguir(fluxo, inicio) or (decodificacao.escrever_e_repartir(fluxo) if inicio <= 0 else None)
        if compartilhado is not None:
            return compartilhado
    return decodificar(video, taxa, inicio)


def quadros_das_faixas(video, taxa, faixas):
    for de, ate in faixas:
        k0 = int(de * taxa)
        for i, (_, quadro) in enumerate(decodificar(video, taxa, k0 / taxa, ate - k0 / taxa)):
            yield k0 + i, quadro


def quadros_do(c, taxa, inicio=0.0, faixas=None):
    if faixas is not None:
        return quadros_das_faixas(c.video, taxa, [(de, min(ate, c.duracao())) for de, ate in faixas if de < c.duracao()])
    pasta = getattr(getattr(c, "op", None), "cache", "")
    if not pasta:
        return quadros_em_cinza(c.video, taxa)
    return quadros_em_cinza(c.video, taxa, inicio, pasta)


def tamanho_do_video(sonda):
    v = next((s for s in sonda["streams"] if s.get("codec_type") == "video"), {})
    return v.get("width"), v.get("height")


def duracao_do_video(sonda):
    v = next((s for s in sonda["streams"] if s.get("codec_type") == "video"), {})
    return float(v.get("duration") or sonda["format"]["duration"])
