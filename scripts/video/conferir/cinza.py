import subprocess

import numpy as np

from scripts.video.conferir.base import FF, ErroDeConferencia

LARGURA, ALTURA = 1920, 1080


def quadros_em_cinza(video, taxa, inicio=0.0):
    ate = ["-ss", f"{inicio:.3f}"] if inicio > 0 else []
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


def tamanho_do_video(sonda):
    v = next((s for s in sonda["streams"] if s.get("codec_type") == "video"), {})
    return v.get("width"), v.get("height")
