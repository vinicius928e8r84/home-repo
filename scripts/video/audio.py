import os
import subprocess
import tempfile

TAXA_HZ = 16000
THREADS_DO_FFMPEG = 2


class ErroDeAudio(Exception):
    pass


def comando_de_extracao(arquivo, destino, faixa, trecho):
    inicio, fim = trecho
    cortes = (["-ss", str(inicio)] if inicio else []) + (["-to", str(fim)] if fim is not None else [])
    return [
        "nice", "-n", "19", "ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-threads", str(THREADS_DO_FFMPEG),
        *cortes, "-i", arquivo, "-map", f"0:a:{faixa}", "-ac", "1", "-ar", str(TAXA_HZ), destino,
    ]


def extrair(arquivo, destino, faixa=1, trecho=(0, None)):
    resposta = subprocess.run(
        comando_de_extracao(arquivo, destino, faixa, trecho), capture_output=True, text=True, check=False
    )
    if resposta.returncode != 0 or not os.path.exists(destino):
        motivo = (resposta.stderr.strip().splitlines() or ["o ffmpeg não gerou o áudio"])[-1]
        raise ErroDeAudio(f"não consegui extrair a faixa de áudio {faixa} de {arquivo}: {motivo}")
    return destino


def pasta_de_trabalho():
    return tempfile.TemporaryDirectory(prefix="video-medir-")
