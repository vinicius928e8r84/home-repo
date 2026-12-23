import subprocess

import numpy as np

from scripts.video.montar.base import FF, com_cano_largo, rodar


def quadros(pd, video, janela, formato):
    a, dur = janela
    fps, w, h = formato
    fios = str(pd.codificacao.fios)
    filtro = f"fps={fps},extractplanes=y,scale={w}:{h}:flags=area,format=gray"
    r = rodar(FF + ["-threads", fios, "-ss", f"{max(0, a):.3f}", "-t", f"{dur:.3f}", "-i", str(video), "-an", "-vf", filtro,
                    "-f", "rawvideo", "-threads", fios, "-"], capture_output=True)
    q = np.frombuffer(r.stdout, dtype=np.uint8)
    return q[: len(q) // (w * h) * (w * h)].reshape(-1, h, w)


def quadro_rgb(pd, video, t, tamanho):
    w, h = tamanho
    fios = str(pd.codificacao.fios)
    r = rodar(FF + ["-threads", fios, "-ss", f"{max(0, t):.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={w}:{h}:flags=area",
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", fios, "-"], capture_output=True)
    if len(r.stdout) < w * h * 3:
        return None
    return np.frombuffer(r.stdout, dtype=np.uint8)[: w * h * 3].reshape(h, w, 3)


def quantos_quadros(arq):
    r = rodar(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(arq)],
              capture_output=True, text=True)
    return int(r.stdout.strip() or 0)


EM_RGB = "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int,format=rgb24"
DE_RGB = "scale=out_color_matrix=bt709:out_range=tv:flags=bicubic+accurate_rnd+full_chroma_inp,format=yuv420p"


def abrir_rgb(pd, video, desde, quantos=None):
    fios, q = str(pd.codificacao.fios), pd.quadro
    limite = [] if quantos is None else ["-frames:v", str(quantos)]
    cmd = FF + ["-threads", fios, "-ss", f"{max(0.0, desde):.6f}", "-i", str(video), "-an"] + limite + [
        "-vf", f"fps={q.fps},scale={q.largura}:{q.altura}:flags=bicubic,{EM_RGB}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", fios, "-"]
    return com_cano_largo(subprocess.Popen(cmd, stdout=subprocess.PIPE))


def ler_rgb(proc, pd):
    w, h = pd.quadro.largura, pd.quadro.altura
    dados = proc.stdout.read(w * h * 3)
    if len(dados) < w * h * 3:
        return None
    return np.frombuffer(dados, dtype=np.uint8).reshape(h, w, 3)


def fechar_rgb(proc):
    proc.stdout.close()
    proc.kill()
    proc.wait()
