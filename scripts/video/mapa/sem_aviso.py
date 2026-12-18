import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

AQUI = Path(__file__).resolve().parent
MODELO = AQUI / "aviso-tldraw.png"
LIMIAR = 0.7
LARGURA, ALTURA = 1920, 1080
USO = "python -m scripts.video.mapa.sem_aviso CLIPE.mp4 [CLIPE.mp4 ...]"


def modelo():
    return np.asarray(Image.open(MODELO).convert("L"))


def pontuacao(quadro_cinza, aviso):
    achado = cv2.matchTemplate(quadro_cinza, aviso, cv2.TM_CCOEFF_NORMED)
    return float(np.nan_to_num(achado, nan=0.0, posinf=0.0, neginf=0.0).max())


def tem_aviso(quadro_rgb, aviso=None):
    cinza = cv2.cvtColor(np.ascontiguousarray(quadro_rgb), cv2.COLOR_RGB2GRAY)
    return pontuacao(cinza, modelo() if aviso is None else aviso)


def quadros_do_clipe(clipe):
    comando = ["ffmpeg", "-v", "error", "-threads", "2", "-i", str(clipe), "-an", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    proc = subprocess.Popen(["nice", "-n", "19", *comando], stdout=subprocess.PIPE)
    tamanho = LARGURA * ALTURA
    while True:
        dados = proc.stdout.read(tamanho)
        if len(dados) < tamanho:
            break
        yield np.frombuffer(dados, np.uint8).reshape(ALTURA, LARGURA)
    proc.stdout.close()
    if proc.wait() != 0:
        raise OSError(f"o ffmpeg não leu {clipe}")


def varrer(quadros, aviso=None, limiar=LIMIAR):
    aviso = modelo() if aviso is None else aviso
    achados, anterior, nota, total = [], None, 0.0, 0
    for n, quadro in enumerate(quadros):
        total += 1
        if anterior is None or not np.array_equal(quadro, anterior):
            nota = pontuacao(quadro, aviso)
            anterior = quadro
        if nota >= limiar:
            achados.append((n, round(nota, 3)))
    return total, achados


def conferir(clipe):
    total, achados = varrer(quadros_do_clipe(clipe))
    return total, achados


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if not args:
        sys.stderr.write(f"uso: {USO}\n")
        return 2
    reprovou = False
    for clipe in args:
        try:
            total, achados = conferir(clipe)
        except OSError as erro:
            sys.stderr.write(f"{erro}\n")
            return 2
        if achados:
            reprovou = True
            sys.stdout.write(f"{clipe}: REPROVADO, o aviso do tldraw aparece em {len(achados)} de {total} quadros (primeiro: {achados[0][0]}, nota {achados[0][1]})\n")
        else:
            sys.stdout.write(f"{clipe}: aprovado, nenhum dos {total} quadros tem o aviso do tldraw\n")
    return 1 if reprovou else 0


if __name__ == "__main__":
    sys.exit(main())
