import hashlib
import os
import wave
from pathlib import Path

import numpy as np

from scripts.video import transcricao, transcricao_pc
from scripts.video.conferir import cache

TAXA = 16000
QUADRO = 320
SILENCIO_RMS = 0.03
SILENCIO_MIN_S = 0.3
TRECHO_MIN_S = 8.0
ACERTOS_MIN = 0.8


def cortes(amostras):
    n = len(amostras) // QUADRO
    if n == 0:
        return []
    rms = np.sqrt((amostras[: n * QUADRO].reshape(n, QUADRO) ** 2).mean(axis=1))
    mudas = np.concatenate(([False], rms < SILENCIO_RMS, [False])).astype(np.int8)
    bordas = np.flatnonzero(np.diff(mudas))
    achados, ultimo = [], 0
    for ini, fim in zip(bordas[::2], bordas[1::2]):
        meio = (ini + fim) * QUADRO // 2
        if fim < n and (fim - ini) * QUADRO >= SILENCIO_MIN_S * TAXA and meio - ultimo >= TRECHO_MIN_S * TAXA:
            achados.append(meio)
            ultimo = meio
    return achados


def gravar_wav(destino, amostras):
    with wave.open(destino, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes((amostras * 32768).astype(np.int16).tobytes())


def configuracao():
    codigo = hashlib.sha256(Path(transcricao.__file__).read_bytes()).hexdigest()
    return [transcricao.MODELO, transcricao.REVISAO, codigo, transcricao_pc.perfil(transcricao.COMPUTE_TYPE)]


def chave_do_trecho(trecho, config):
    return ["trecho", hashlib.sha256(trecho.tobytes()).hexdigest()], ("trecho-whisper", *config)


def guardado(pasta, trecho, config):
    quem, dados = chave_do_trecho(trecho, config)
    return bool(pasta) and cache.caminho(pasta, dados[0], cache.chave(quem, dados), "json").is_file()


def transcrever_em_trechos(motor, wav, pasta, trabalho):
    amostras = transcricao.ler_wav(wav)
    limites = [0, *cortes(amostras), len(amostras)]
    pares = list(zip(limites, limites[1:]))
    config = configuracao()
    acertos = sum(guardado(pasta, amostras[i:f], config) for i, f in pares)
    frio = acertos < ACERTOS_MIN * len(pares)
    palavras, refeitos, inteira = [], 0, []

    def refazer(trecho, ini, fim):
        nonlocal refeitos
        refeitos += 1
        if frio:
            if not inteira:
                inteira.append(transcricao.transcrever(motor, wav, 0.0))
            return [{**p, "inicio": round(p["inicio"] - ini / TAXA, 3), "fim": round(p["fim"] - ini / TAXA, 3)}
                    for p in inteira[0] if ini <= p["inicio"] * TAXA < fim or (fim == len(amostras) and p["inicio"] * TAXA >= fim)]
        parcial = os.path.join(trabalho, f"trecho-{ini}.wav")
        gravar_wav(parcial, trecho)
        return transcricao.transcrever(motor, parcial, 0.0)

    for ini, fim in pares:
        trecho = amostras[ini:fim]
        quem, dados = chave_do_trecho(trecho, config)
        feitas = cache.lembrar_json(pasta, quem, dados, lambda t=trecho, i=ini, f=fim: refazer(t, i, f))
        palavras += [{**p, "inicio": round(p["inicio"] + ini / TAXA, 3), "fim": round(p["fim"] + ini / TAXA, 3)} for p in feitas]
    return palavras, refeitos
