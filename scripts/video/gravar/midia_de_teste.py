import os
import subprocess
import wave

import numpy

from scripts.video.gravar.som import TAXA_HZ


def voz(segundos=10.0, pico_db=-3.0, ruido_db=-65.0, buracos=False):
    gerador = numpy.random.default_rng(round(abs(pico_db)))
    t = numpy.arange(int(segundos * TAXA_HZ)) / TAXA_HZ
    envelope = numpy.clip(numpy.sin(2 * numpy.pi * 1.5 * t), 0, None) ** 0.5
    tom = sum(numpy.sin(2 * numpy.pi * 130 * k * t) / k for k in range(1, 8))
    onda = tom * envelope
    onda = onda / numpy.abs(onda).max() * 10 ** (pico_db / 20)
    onda = onda + gerador.normal(0, 10 ** (ruido_db / 20), len(t))
    if buracos:
        onda[envelope < 0.05] = 0.0
    return numpy.clip(onda, -1.0, 1.0)


def silencio(segundos=10.0):
    return numpy.zeros(int(segundos * TAXA_HZ))


def escrever_wav(onda, caminho):
    inteiros = numpy.round(numpy.clip(onda, -1.0, 1.0) * 32767).astype(numpy.int16)
    with wave.open(caminho, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(TAXA_HZ)
        arquivo.writeframes(inteiros.tobytes())
    return caminho


def rodar(comando):
    resposta = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-threads", "2", *comando], capture_output=True, text=True, check=False)
    if resposta.returncode != 0:
        raise RuntimeError(resposta.stderr)


def com_som(pasta, nome, faixas):
    entradas, mapas = [], []
    for i, onda in enumerate(faixas):
        entradas += ["-i", escrever_wav(onda, os.path.join(pasta, f"{nome}-{i}.wav"))]
        mapas += ["-map", f"{i}:a"]
    destino = os.path.join(pasta, f"{nome}.mkv")
    rodar([*entradas, *mapas, "-c:a", "pcm_s16le", destino])
    return destino


def video_de(pasta, nome, fonte, segundos, **extras):
    faixas, atraso_do_som = extras.get("faixas", ()), extras.get("atraso_do_som", 0.0)
    destino = os.path.join(pasta, f"{nome}.mkv")
    entradas = ["-f", "lavfi", "-i", f"{fonte}{':' if '=' in fonte else '='}s=320x180:r=10:d={segundos}"]
    mapas = ["-map", "0:v"]
    for i, onda in enumerate(faixas):
        wav = escrever_wav(onda, os.path.join(pasta, f"{nome}-{i}.wav"))
        entradas += (["-itsoffset", str(atraso_do_som)] if atraso_do_som else []) + ["-i", wav]
        mapas += ["-map", f"{i + 1}:a"]
    rodar([*entradas, *mapas, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", destino])
    return destino


def emendar(pasta, nome, partes):
    entradas = [parte for p in partes for parte in ("-i", p)]
    juncao = "".join(f"[{i}:v]" for i in range(len(partes)))
    destino = os.path.join(pasta, f"{nome}.mkv")
    rodar([*entradas, "-filter_complex", f"{juncao}concat=n={len(partes)}:v=1:a=0[v]", "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", destino])
    return destino
