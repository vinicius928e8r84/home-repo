import subprocess
from collections import deque

import numpy as np

from scripts.video.conferir.base import FF, LIMITES, ErroDeConferencia, mmss

GRUPO = "piscada"
NOME = "nenhuma tela pisca: muda por um instante e volta"
TAXA = 30


def ler_quadros(video):
    lim = LIMITES["piscada"]
    largura, altura = lim["largura"], lim["altura"]
    cmd = [*FF, "-i", str(video), "-an", "-vf", f"fps={TAXA},scale={largura}:{altura}", "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    processo = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    try:
        while len(lido := processo.stdout.read(largura * altura)) == largura * altura:
            yield np.frombuffer(lido, np.uint8).astype(np.int16)
    finally:
        processo.stdout.close()
        saiu = processo.wait()
    if saiu:
        raise ErroDeConferencia(f"o ffmpeg não leu {video} inteiro (saiu com {saiu}); as piscadas não foram medidas")


def diferenca(a, b):
    return float(np.abs(a - b).mean())


def quadros_ate_voltar(janela):
    lim = LIMITES["piscada"]
    antes, novo = janela[0], janela[1]
    if diferenca(antes, novo) <= lim["muda"]:
        return 0
    for k in range(2, len(janela)):
        if diferenca(antes, janela[k]) < lim["volta"] and diferenca(novo, janela[k]) > lim["muda"]:
            return k - 1
    return 0


def piscadas(quadros):
    lim = LIMITES["piscada"]
    quadros, janela, i, achadas = iter(quadros), deque(), 1, []
    while True:
        while len(janela) < lim["quadros"] + 2 and (q := next(quadros, None)) is not None:
            janela.append(q)
        if len(janela) < 3:
            return achadas
        dura = quadros_ate_voltar(janela)
        if dura:
            achadas.append((i, dura))
        for _ in range(dura + 1):
            janela.popleft()
        i += dura + 1


def conferir_piscada(c):
    achados = [f"{mmss(i / TAXA)}: a tela muda por {n} quadro{'s' if n > 1 else ''} e volta" for i, n in piscadas(ler_quadros(c.video))]
    limite = LIMITES["piscada"]["quadros"]
    c.rel.aviso(GRUPO, NOME, achados, f"nenhuma tela que muda e volta em até {limite} quadros")
