import wave
from pathlib import Path

import numpy as np

from scripts.video.montar.audio import gerar_papel, ler_wav
from scripts.video.montar.tempo import inicio_das_cenas
from scripts.video.montar.velocidade import saida

SONS = Path(__file__).resolve().parents[1] / "sons"


def _som(nome, sr):
    with wave.open(str(SONS / nome)) as w:
        origem = w.getframerate()
    x = ler_wav(SONS / nome).mean(axis=1)
    if origem == sr:
        return x
    n = round(len(x) * sr / origem)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def nivel_da_voz(v):
    ativo = v[np.abs(v) > 0.01]
    return float(np.sqrt(np.mean(ativo ** 2))) if len(ativo) else 0.0


def _na(mix, som, i, ganho):
    i = max(0, int(i))
    s = som[: max(0, len(mix) - i)] * ganho
    mix[i:i + len(s)] += s[:, None] if mix.ndim == 2 else s


def momentos_das_pecas(chaves, ef):
    out, ultimo = [], -1e9
    for t in sorted(chaves):
        if t - ultimo >= ef.intervalo:
            out.append(t)
            ultimo = t
    return out


def aplicar(P, segs, mix, voz):
    v, pal, *resto = voz
    entradas = resto[0] if resto else None
    ef, sr = P.pd.som.efeitos, P.pd.quadro.amostragem
    ref = nivel_da_voz(v) * P.pd.som.voz_no_mix
    de = lambda db: ref * 10 ** (db / 20)
    abre = _som("open_003.wav", sr) * ef.abre
    papel = gerar_papel(sr)[:, 0] * ef.papel
    cena = np.zeros(max(len(abre), len(papel)), dtype=np.float32)
    cena[:len(abre)] += abre
    cena[:len(papel)] += papel
    ini = inicio_das_cenas(segs)
    trocas = [saida(P, ini[c]) for c in sorted(ini)[1:]]
    for t in trocas:
        _na(mix, cena, round((t - ef.cena_antes) * sr), de(ef.cena_db) / max(1e-6, float(np.abs(cena).max())))
    sons = [_som("scratch_002.wav", sr), _som("drop_002.wav", sr)]
    pecas = momentos_das_pecas(entradas if entradas else [saida(P, w["t"]) for w in pal if w.get("chave")], ef)
    for n, t in enumerate(pecas):
        s = sons[n % 2]
        _na(mix, s, round((t - ef.peca_antes) * sr), de(ef.peca_db) / max(1e-6, float(np.abs(s).max())))
    return trocas, pecas
