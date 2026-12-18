import subprocess

from scripts.video.conferir import cache


def resumo_do_fluxo(video, faixa):
    cmd = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(video), "-map", faixa, "-c", "copy", "-f", "md5", "-"]
    feito = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    resumo = feito.stdout.decode("utf-8", "replace").strip()
    return resumo if not feito.returncode and resumo.startswith("MD5=") else None


def identidade_do_video(video):
    resumo = resumo_do_fluxo(video, "0:v:0")
    return ["imagem", resumo] if resumo else cache.identidade_do_arquivo(video)
