import wave

import numpy as np

from scripts.video.conferir.base import LIMITES, mmss

NOME = "10 música até o fim do vídeo"


def janelas_mudas(x, sr, ate, piso):
    passo = int(LIMITES["som"]["musica_janela_s"] * sr)
    mudas = []
    for i in range(0, max(0, min(len(x), int(ate * sr)) - passo + 1), passo):
        q = x[i:i + passo].astype(np.float64)
        if 20 * np.log10(np.sqrt(np.mean(q * q)) + 1e-12) < piso:
            mudas.append(i / sr)
    return mudas


def ler(caminho):
    with wave.open(str(caminho), "rb") as w:
        sr, ch = w.getframerate(), w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, ch).mean(axis=1) / 32768
    return x, sr


def achados(x, sr, duracao, sai):
    lim = LIMITES["som"]
    falta = duracao - len(x) / sr
    saida = [f"a faixa de música acaba {falta:.1f} s antes do vídeo"] if falta > lim["musica_janela_s"] else []
    mudas = janelas_mudas(x, sr, duracao - sai, lim["musica_piso_db"])
    if mudas:
        saida.append(f"música muda (abaixo de {lim['musica_piso_db']} dB) em {len(mudas)} janelas de {lim['musica_janela_s']:.0f} s, a primeira em {mmss(mudas[0])}")
    return saida


def conferir_musica(c):
    if getattr(c.parte, "trab", None) is None:
        c.rel.sem_medida("estilo", NOME, "sem a lista de cortes (--parte) não acho a faixa de música da montagem")
        return
    arq = c.parte.trab / "musica.wav"
    if not arq.exists():
        c.rel.trava("estilo", NOME, [f"não achei {arq}: monte o som de novo"], "")
        return
    x, sr = ler(arq)
    duracao = c.duracao()
    c.rel.trava("estilo", NOME, achados(x, sr, duracao, c.parte.pd.som.musica.sai), f"música soando de 0:00 até {mmss(duracao)}, sem janela muda antes da saída")
