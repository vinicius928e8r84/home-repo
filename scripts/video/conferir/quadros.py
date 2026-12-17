import subprocess

import numpy as np

from scripts.video.conferir.base import FF, ErroDeConferencia


def em_cinza(video, taxa, largura, altura):
    cmd = FF + ["-i", str(video), "-an", "-vf", f"fps={taxa}", "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    tamanho = largura * altura
    k = 0
    try:
        while True:
            b = p.stdout.read(tamanho)
            if len(b) < tamanho:
                break
            yield k, np.frombuffer(b, np.uint8).reshape(altura, largura)
            k += 1
    finally:
        p.stdout.close()
        p.kill()
        p.wait()
    if k == 0:
        raise ErroDeConferencia(f"não consegui ler os quadros de {video}")


def tamanho_do_video(sonda):
    v = next((s for s in sonda["streams"] if s.get("codec_type") == "video"), {})
    return v.get("width"), v.get("height")
