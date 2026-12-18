import numpy as np

from scripts.video.montar.emenda import rampa

BLOCO = 4096
BLOCOS = 64
MENOR_LACO = 0.1


def teto_da_sala(db, limiar, tz):
    real = db[(db > tz.digital) & (db < limiar)]
    return min(float(limiar), float(np.median(real)) + tz.volume) if len(real) else float(limiar)


def corridas_reais(db, faixa, janela, passos):
    digital, teto = faixa
    i0, i1 = max(0, int(round(janela[0] * 100))), min(len(db), int(round(janela[1] * 100)))
    q = db[i0:i1]
    d = np.diff(np.concatenate([[0], ((q > digital) & (q < teto)).astype(np.int8), [0]]))
    return [(i0 + int(a), i0 + int(b)) for a, b in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)) if b - a >= passos]


def _nota_da_corrida(db, perto):
    def nota(c):
        return (round(float(db[c[0]:c[1]].max()) / 3), abs((c[0] + c[1]) / 200 - perto))
    return nota


def trecho_real(P, f, mic, pedido):
    perto, n = pedido
    sr, tz = P.pd.quadro.amostragem, P.pd.som.tom_de_sala
    passos = int(np.ceil((n / sr + tz.folga) * 100 - 1e-6))
    faixa = (tz.digital, teto_da_sala(f.db, f.limiar, tz))
    for raio in tz.raios:
        achadas = corridas_reais(f.db, faixa, (max(0.0, perto - raio), perto + raio), passos)
        if achadas:
            a, b = min(achadas, key=_nota_da_corrida(f.db, perto))
            i = int((a + b) / 200 * sr) - n // 2
            return np.array(mic[i:i + n], dtype=np.float32) / 32768
    return None


def em_laco(curto, n, larg):
    larg = min(larg, len(curto) // 4)
    saida, r = curto.copy(), rampa(larg)
    while len(saida) < n:
        emenda = saida[len(saida) - larg:] * (1 - r) + curto[:larg] * r
        saida = np.concatenate([saida[:len(saida) - larg], emenda, curto[larg:]])
    return saida[:n]


def _forma_do_take(mic, centro, raio):
    a, b = max(0, centro - raio), min(len(mic), centro + raio)
    janela = np.hanning(BLOCO)
    soma, quantos = np.zeros(BLOCO // 2 + 1), 0
    for i in np.linspace(a, max(a, b - BLOCO), BLOCOS).astype(int):
        bloco = np.asarray(mic[i:i + BLOCO], dtype=np.float32)
        if len(bloco) == BLOCO and bloco.any():
            soma += np.abs(np.fft.rfft(bloco * janela))
            quantos += 1
    return soma / quantos if quantos else np.ones(BLOCO // 2 + 1)


def sintetico(P, mic, pedido):
    perto, n = pedido
    sr, tz = P.pd.quadro.amostragem, P.pd.som.tom_de_sala
    forma = _forma_do_take(mic, int(perto * sr), int(tz.raios[0] * sr))
    branco = np.fft.rfft(np.random.default_rng(int(round(perto * 100))).standard_normal(max(n, 2)))
    cor = np.interp(np.linspace(0.0, 1.0, len(branco)), np.linspace(0.0, 1.0, len(forma)), forma)
    x = np.fft.irfft(branco * cor, max(n, 2))[:n]
    return (x * 10 ** (tz.sintetico / 20) / max(float(np.sqrt(np.mean(x ** 2))), 1e-12)).astype(np.float32)


def tom_de_sala(P, f, mic, trecho):
    perto, n = trecho
    sr, tz = P.pd.quadro.amostragem, P.pd.som.tom_de_sala
    real = trecho_real(P, f, mic, (perto, n))
    if real is not None:
        return real
    curto = n // 2
    while curto >= int(MENOR_LACO * sr):
        real = trecho_real(P, f, mic, (perto, curto))
        if real is not None:
            return em_laco(real, n, int(tz.transicao * sr))
        curto //= 2
    return sintetico(P, mic, (perto, n))


def buracos(x, tz, sr):
    mudo = np.abs(x) <= tz.mudo
    d = np.diff(np.concatenate([[0], mudo.astype(np.int8), [0]]))
    return [(int(i), int(j)) for i, j in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)) if j - i >= int(tz.buraco * sr)]


def preencher_buracos(P, p, mic, x):
    q, tz = P.pd.quadro, P.pd.som.tom_de_sala
    sr, f = q.amostragem, P.fontes[p["fonte"]]
    achados = buracos(x, tz, sr)
    for i, j in achados:
        tom = tom_de_sala(P, f, mic, (p["f0"] / q.fps + (i + j) / 2 / sr, j - i))
        larg = min(int(tz.transicao * sr), (j - i) // 2)
        ganho = np.ones(j - i, dtype=np.float32)
        if i > 0 and larg:
            ganho[:larg] = rampa(larg)
        if j < len(x) and larg:
            ganho[len(ganho) - larg:] = rampa(larg)[::-1]
        x[i:j] += tom * ganho
    return achados
