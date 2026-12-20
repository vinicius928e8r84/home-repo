import os
import wave

import numpy as np

from scripts.video import transcricao
from scripts.video.conferir import sincronia
from scripts.video.conferir.base import LIMITES
from scripts.video.conferir.cortes import pecas_no_video
from scripts.video.montar.fala_final import fluxo
from scripts.video.montar.velocidade import saida, velocidade_em

TAXA = 16000
JANELA = TAXA // 200
PASSO = TAXA // 1000
MARGEM_MS = 300
FOLGA_MS = 200
CURTA_S = 0.8
COLADA_S = 0.05


def envelope(x):
    c = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    i = np.arange(0, len(x) - JANELA, PASSO)
    return np.maximum(10 * np.log10((c[i + JANELA] - c[i]) / JANELA + 1e-12), -34.0)


def da_fonte(fonte, de, ate):
    x, sr = sincronia.ler_trecho(fonte.mic, de, ate)
    f = sr // TAXA
    return x[: len(x) // f * f].reshape(-1, f).mean(axis=1) if f > 1 else x


def casa(P, peca, voz):
    vel = velocidade_em(P, peca["t"])
    s0, d, T0 = sincronia.janela_do_som(peca, vel)
    if d < CURTA_S or s0 < MARGEM_MS / 1000:
        return None
    mic = da_fonte(P.fontes[peca["fonte"]], s0 - MARGEM_MS / 1000, s0 + d + MARGEM_MS / 1000)
    fim = voz[int((T0 - MARGEM_MS / 1000) * TAXA):int((T0 + d / vel + MARGEM_MS / 1000) * TAXA)]
    eo, ef = envelope(mic), envelope(fim)
    k = np.arange(int(d / vel * 1000))
    if len(ef) < MARGEM_MS + len(k) + FOLGA_MS or len(eo) < int(MARGEM_MS + k[-1] * vel) + 2:
        return None
    return sincronia.correlacao_do_som(eo[(MARGEM_MS + k * vel).astype(int)], ef, FOLGA_MS)[1] >= LIMITES["sincronia"]["correlacao_minima"]


def palavras_mapeadas(P, pecas):
    certezas = {(f.nome, w["s"], w["e"]): w.get("p") for f in P.fontes.values() for w in f.palavras}
    fps, mapeadas = P.pd.quadro.fps, []
    for w in fluxo(P, pecas):
        s = pecas[w["peca"]]
        fim_da_peca = (s["f0"] + s["n"]) / fps
        if s.get("tom") is not None:
            fim_da_peca = min(s["tom"], fim_da_peca)
        fim = max(w["t"], s["t"] + min(w["e"], fim_da_peca) - s["f0"] / fps)
        dita = {"inicio": round(saida(P, w["t"]), 3), "fim": round(saida(P, fim), 3), "palavra": w["w"], "certeza": certezas.get((s["fonte"], w["s"], w["e"]))}
        mapeadas.append((w["peca"], dita))
    return mapeadas


def pecas_que_caem(P, pecas, mapeadas, voz):
    vereditos = {i: casa(P, pecas[i], voz) for i in {i for i, _ in mapeadas}}
    do_take = {}
    for i, v in vereditos.items():
        do_take.setdefault(pecas[i]["k"], []).append(v)
    return sorted(i for i, v in vereditos.items() if v is False or (v is None and (False in do_take[pecas[i]["k"]] or True not in do_take[pecas[i]["k"]])))


def trechos_a_refazer(pecas, caem):
    trechos = []
    for i in caem:
        if trechos and pecas[i]["v0"] - trechos[-1][1] < COLADA_S:
            trechos[-1][1] = pecas[i]["v1"]
        else:
            trechos.append([pecas[i]["v0"], pecas[i]["v1"]])
    return trechos


def gravar_trecho(destino, voz, ini, fim):
    with wave.open(destino, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes((voz[int(ini * TAXA):int(fim * TAXA)] * 32768).astype(np.int16).tobytes())


def ditas_pela_fonte(P, wav, pasta, carregar_motor):
    try:
        pecas = pecas_no_video(P)
        mapeadas = palavras_mapeadas(P, pecas)
    except (OSError, ValueError, KeyError):
        return None
    if not mapeadas:
        return None
    voz = transcricao.ler_wav(wav)
    caem = pecas_que_caem(P, pecas, mapeadas, voz)
    ditas = [p for i, p in mapeadas if i not in caem]
    motor = None
    for ini, fim in trechos_a_refazer(pecas, caem):
        motor = motor or carregar_motor()
        parcial = os.path.join(pasta, f"peca-{int(ini * 1000)}.wav")
        gravar_trecho(parcial, voz, ini, fim)
        ditas += transcricao.transcrever(motor, parcial, ini)
    return sorted(ditas, key=lambda p: p["inicio"])
