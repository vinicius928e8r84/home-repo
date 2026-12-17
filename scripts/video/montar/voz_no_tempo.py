import struct

import numpy as np

from scripts.video.montar.base import FF, ErroDeMontagem, rodar

CONTEXTO = 0.25
FUSAO = 0.008


def gravar_wav_f32(caminho, x, sr):
    dados = np.asarray(x, dtype="<f4").tobytes()
    cabeca = b"RIFF" + struct.pack("<I", 36 + len(dados)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 3, 1, sr, sr * 4, 4, 32)
    with open(caminho, "wb") as f:
        f.write(cabeca + b"data" + struct.pack("<I", len(dados)) + dados)


def atempo(x, vel, sr, fios=2):
    if abs(vel - 1.0) < 1e-9:
        return np.asarray(x, dtype=np.float32)
    cmd = FF + ["-threads", str(fios), "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0", "-af", f"atempo={vel:.6f}", "-f", "f32le", "pipe:1"]
    r = rodar(cmd, input=np.asarray(x, dtype="<f4").tobytes(), capture_output=True)
    if r.returncode:
        raise ErroDeMontagem(f"falhou a aceleracao da voz em {vel}")
    return np.frombuffer(r.stdout, dtype="<f4")


def pedacos(R, n, sr):
    mud = R.mudancas()
    out = []
    for i, (t, v) in enumerate(mud):
        a = min(n, max(0, int(round(t * sr))))
        b = min(n, int(round(mud[i + 1][0] * sr))) if i + 1 < len(mud) else n
        if b > a:
            out.append((a, b, v))
    return out


def _janela(total, meio, primeiro, ultimo):
    w = np.ones(total, dtype=np.float32)
    if meio and not primeiro:
        w[:2 * meio] = np.linspace(0.0, 1.0, 2 * meio, dtype=np.float32)
    if meio and not ultimo:
        w[total - 2 * meio:] = np.linspace(1.0, 0.0, 2 * meio, dtype=np.float32)
    return w


def _recortar(y, inicio, total):
    antes = max(0, -inicio)
    util = y[max(0, inicio):max(0, inicio + total)]
    return np.pad(util, (antes, total - antes - len(util)))[:total]


def acelerar_sinal(x, R, sr, acelera=atempo):
    n = len(x)

    def saida_de(i):
        return int(round(R.saida(i / sr) * sr))

    out = np.zeros(saida_de(n), dtype=np.float32)
    lista, meio, ctx = pedacos(R, n, sr), int(FUSAO * sr), int(CONTEXTO * sr)
    for k, (a, b, v) in enumerate(lista):
        ca, cb = min(a, ctx), min(n - b, ctx)
        y = acelera(x[a - ca:b + cb], v, sr)
        oa, ob = saida_de(a), saida_de(b)
        total = ob - oa + 2 * meio
        peca = _recortar(y, int(round(ca / v)) - meio, total) * _janela(total, meio, k == 0, k == len(lista) - 1)
        i0 = oa - meio
        d0, d1 = max(0, i0), min(len(out), i0 + total)
        out[d0:d1] += peca[d0 - i0:d1 - i0]
    return out


def acelerar(P, bruta, tratada):
    sr = P.pd.quadro.amostragem
    x = np.fromfile(bruta, dtype="<f4")
    gravar_wav_f32(tratada, acelerar_sinal(x, P.relogio, sr, lambda y, v, s: atempo(y, v, s, P.pd.codificacao.fios)), sr)
    bruta.unlink()
