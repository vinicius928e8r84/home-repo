import re
import subprocess
import wave

import numpy as np

from scripts.video.montar.base import FF, ErroDeMontagem, rodar

LIMITE_DO_VOLUME_S = 900


def ler_wav(path):
    with wave.open(str(path)) as w:
        ch, raw = w.getnchannels(), w.readframes(w.getnframes())
    return (np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768).reshape(-1, ch)


def ler_musica(path, sr, dur):
    if str(path).lower().endswith(".wav"):
        return ler_wav(path)
    r = rodar(FF + ["-threads", "2", "-t", f"{dur:.3f}", "-i", str(path), "-ac", "2", "-ar", str(sr), "-f", "s16le", "-"], capture_output=True)
    if r.returncode or not r.stdout:
        raise ValueError(f"nao consegui decodificar a musica {path}")
    return (np.frombuffer(r.stdout, dtype="<i2").astype(np.float32) / 32768).reshape(-1, 2)


def sem_silencio_no_fim(x, limiar=0.002):
    forte = np.flatnonzero(np.abs(x).max(axis=1) > limiar) if x.ndim == 2 else np.flatnonzero(np.abs(x) > limiar)
    return x[: forte[-1] + 1] if len(forte) else x


def repetir(x, n, sr, fusao=2.0):
    if len(x) >= n or len(x) == 0:
        return np.pad(x, ((0, max(0, n - len(x))), (0, 0)))[:n]
    c = min(int(fusao * sr), len(x) // 2)
    r = np.linspace(0.0, 1.0, c, dtype=np.float32)[:, None]
    saida = x
    while len(saida) < n:
        saida = np.concatenate([saida[:-c] if c else saida, saida[-c:] * (1 - r) + x[:c] * r if c else x[:0], x[c:]])
    return saida[:n]


def amostras(x):
    return np.clip(np.round(x * 32767), -32768, 32767).astype("<i2").tobytes()


def gravar_wav(path, x, sr):
    x = np.asarray(x)
    x = x.reshape(len(x), -1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(x.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(amostras(x))


def lufs(path, fios=2):
    try:
        r = rodar(["nice", "-n", "19", "ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-threads", str(fios), "-i", str(path), "-vn", "-af", "ebur128", "-f", "null", "-"],
                  capture_output=True, text=True, timeout=LIMITE_DO_VOLUME_S)
    except subprocess.TimeoutExpired as erro:
        raise ErroDeMontagem(f"medir o volume de {path}: passou de {LIMITE_DO_VOLUME_S} s e foi parado") from erro
    resumo = re.search(r"Summary:.*?I:\s+(-?[\d.]+) LUFS", r.stderr, re.S)
    if r.returncode or not resumo:
        raise ErroDeMontagem(f"medir o volume de {path}: o ffmpeg morreu antes do fim (saida {r.returncode})")
    return float(resumo.group(1))


def gerar_whoosh(sr):
    rng = np.random.default_rng(7)
    n = int(0.6 * sr)
    t = np.arange(n) / sr
    ruido = rng.standard_normal(n)
    saida = np.zeros(n)
    for larg in (96, 48, 24, 12, 6):
        saida += np.convolve(ruido, np.ones(larg) / larg, mode="same") * np.exp(-((np.log2(larg) - (6.5 - 4.0 * t / 0.6)) ** 2) / 1.2)
    saida *= np.sin(np.pi * np.clip(t / 0.6, 0, 1)) ** 2.2
    saida /= np.abs(saida).max()
    return np.stack([saida, saida[::-1]], axis=1)


def gerar_papel(sr, dur=0.26):
    rng = np.random.default_rng(42)
    n = int(dur * sr)
    t = np.arange(n) / sr
    x = np.convolve(rng.standard_normal(n), np.ones(24) / 24, mode="same") * np.sin(np.pi * t / dur) ** 2
    x *= np.minimum(1, t / 0.008) * np.minimum(1, (dur - t) / 0.012)
    x /= np.abs(x).max()
    return np.stack([x, x], axis=1)


def _hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def _base_do_compasso(out, ac, tempos):
    a, b, tt, env = tempos
    pad = sum(np.sin(2 * np.pi * _hz(m) * tt) + 0.4 * np.sin(2 * np.pi * _hz(m) * 2 * tt) for m in ac) * env
    out[a:b] += (pad * 0.12)[:, None]
    out[a:b] += (np.sin(2 * np.pi * _hz(ac[0] - 12) * tt) * env * 0.35)[:, None]


def _arpejo(out, ac, janela, beat):
    a, b, sr = janela
    for s in range(8):
        ia = int(s * beat / 2 * sr)
        if ia >= b - a:
            continue
        m = min(int(0.35 * sr), b - a - ia)
        tn = np.arange(m) / sr
        pluck = np.sin(2 * np.pi * _hz(ac[[0, 1, 2, 1][s % 4]] + 12) * tn) * np.exp(-tn * 9) * 0.18
        out[a + ia:a + ia + m, 0 if s % 2 else 1] += pluck
        out[a + ia:a + ia + m, 1 if s % 2 else 0] += pluck * 0.5


def _bumbo(out, janela, beat):
    a, b, sr = janela
    for q in (0, 2):
        ia = int(q * beat * sr)
        m = min(int(0.25 * sr), b - a - ia)
        if m > 0:
            tn = np.arange(m) / sr
            out[a + ia:a + ia + m] += (np.sin(2 * np.pi * (45 + 80 * np.exp(-tn * 30)) * tn) * np.exp(-tn * 14) * 0.5)[:, None]


def gerar_musica(dur, sr, mu):
    n = int(round(dur * sr))
    t = np.arange(n) / sr
    beat = 60 / mu.bpm
    out = np.zeros((n, 2))
    compasso = 4 * beat
    for i in range(int(dur / compasso) + 1):
        a, b = int(i * compasso * sr), min(n, int((i + 1) * compasso * sr))
        if a >= n:
            break
        tt = np.arange(b - a) / sr
        env = np.clip(tt / 0.8, 0, 1) * np.clip((compasso - tt) / 0.6, 0, 1)
        ac = mu.acordes[i % 4]
        _base_do_compasso(out, ac, (a, b, tt, env))
        _arpejo(out, ac, (a, b, sr), beat)
        _bumbo(out, (a, b, sr), beat)
    out *= np.clip(t / mu.entra, 0, 1)[:, None] * np.clip((dur - t) / mu.sai, 0, 1)[:, None]
    return out
