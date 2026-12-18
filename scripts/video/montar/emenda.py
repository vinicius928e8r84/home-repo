import numpy as np

from scripts.video.montar.base import ErroDeMontagem

SILENCIO_DIGITAL = -100.0


def borda_do_tom(P, p, n):
    sr, fps = P.pd.quadro.amostragem, P.pd.quadro.fps
    i0 = max(0, int(round((p["tom"] - p["f0"] / fps) * sr)))
    return i0, min(int(p.get("cauda", P.pd.som.tom_de_sala.transicao) * sr), i0, n)


def _nivel(x):
    return float(10 * np.log10(float(np.mean(x ** 2)) + 1e-12)) if len(x) else -120.0


def _degrau(x):
    return float(np.abs(np.diff(x)).max()) if len(x) > 1 else 0.0


def sala_em_volta(f, perto, raio):
    q = f.db[max(0, int((perto - raio) * 100)):int((perto + raio) * 100)]
    q = q[q < f.limiar]
    return float(np.median(q)) if len(q) else None


def rampa(larg):
    return np.linspace(0.0, 1.0, larg, dtype=np.float32)


def degrau_da_sala(P, p, mic):
    f, tz = P.fontes[p["fonte"]], P.pd.som.tom_de_sala
    n = P.pd.quadro.amostragem // 100
    a, b = max(0, int((p["tom"] - tz.raios[0]) * 100)), int((p["tom"] + tz.raios[0]) * 100)
    quietas = np.flatnonzero(f.db[a:b] < f.limiar) + a
    passos = [_degrau(np.asarray(mic[j * n:(j + 1) * n], dtype=np.float32) / 32768) for j in quietas]
    return float(np.percentile(passos, tz.percentil_sala)) if passos else 0.0


def _pior_degrau(P, p, x, mic):
    tz, sr = P.pd.som.tom_de_sala, P.pd.quadro.amostragem
    i0, larg = borda_do_tom(P, p, len(x))
    k0, b = max(1, i0 - larg), len(x)
    sala = max(degrau_da_sala(P, p, mic), 10 ** (tz.piso / 20))
    if b <= k0:
        return 0.0, sala
    peso = np.concatenate([1 - rampa(larg), np.zeros(b - i0 + 1)])[np.arange(k0, b) - (i0 - larg)]
    aceito = sala + peso * _degrau(x[max(0, k0 - 1 - int(tz.janela_fala * sr)):k0 - 1])
    d = np.abs(np.diff(x[k0 - 1:b]))
    k = int(np.argmax(d / aceito))
    return float(d[k]), float(aceito[k])


def medir(P, p, x, mic):
    f, tz = P.fontes[p["fonte"]], P.pd.som.tom_de_sala
    emenda, aceito = _pior_degrau(P, p, x, mic)
    return {"tom": _nivel(x[borda_do_tom(P, p, len(x))[0]:]), "sala": sala_em_volta(f, p["tom"], tz.raios[0]), "emenda": emenda, "aceito": aceito}


def conferir_recorte(P, p, x, mic):
    m, tz = medir(P, p, x, mic), P.pd.som.tom_de_sala
    quem = f"trecho {p['k'] + 1}, recorte por dentro"
    if m["sala"] is None:
        raise ErroDeMontagem(f"{quem}: nao ha silencio do original perto do recorte para comparar o volume do tom de sala")
    if borda_do_tom(P, p, len(x))[0] < len(x) and m["tom"] <= SILENCIO_DIGITAL:
        raise ErroDeMontagem(f"{quem}: o tom de sala que completa a folga esta em {m['tom']:.1f} dB, silencio digital (limite {SILENCIO_DIGITAL:.0f} dB)")
    if abs(max(m["tom"], tz.piso) - max(m["sala"], tz.piso)) > tz.volume + 1e-6:
        raise ErroDeMontagem(f"{quem}: o tom de sala que completa a folga esta em {m['tom']:.1f} dB e a sala em volta em {m['sala']:.1f} dB; "
                             f"a diferenca passa de {tz.volume:.0f} dB (som.tom_de_sala.volume) e o volume nao casa")
    if m["emenda"] > m["aceito"] * tz.clique + 1e-9:
        raise ErroDeMontagem(f"{quem}: clique na emenda, um degrau de {m['emenda']:.4f} entre duas amostras; a sala do original e a fala que some ali "
                             f"aceitam {m['aceito']:.4f} (som.tom_de_sala.clique)")
    return m


def _inteira(p, fps):
    fim = (p["f0"] + p["n"]) / fps
    return ("tom" not in p and p.get("b", fim) >= fim, "tom_antes" not in p and p.get("a", 0.0) <= p["f0"] / fps)


def coladas(segs, fps):
    juntas = [False]
    for ant, p in zip(segs, segs[1:]):
        segue = (ant["fonte"], ant["k"], ant["f0"] + ant["n"]) == (p["fonte"], p["k"], p["f0"])
        juntas.append(segue and _inteira(ant, fps)[0] and _inteira(p, fps)[1])
    return list(zip(juntas, juntas[1:] + [False]))


def borda_da_cabeca(P, p, n):
    sr, fps = P.pd.quadro.amostragem, P.pd.quadro.fps
    fim = min(n, max(0, int(round((p["tom_antes"] - p["f0"] / fps) * sr))))
    larg = min(int(P.pd.som.tom_de_sala.transicao * sr), fim)
    return fim - larg, larg


def conferir_cabeca(P, p, x, mic):
    f, tz = P.fontes[p["fonte"]], P.pd.som.tom_de_sala
    i1, larg = borda_da_cabeca(P, p, len(x))
    quem = f"trecho {p['k'] + 1}, recorte por dentro (cabeca)"
    sala = sala_em_volta(f, p["tom_antes"], tz.raios[0])
    if sala is None:
        raise ErroDeMontagem(f"{quem}: nao ha silencio do original perto do recorte para comparar o volume do tom de sala")
    tom = _nivel(x[:i1])
    if i1 > 0 and tom <= SILENCIO_DIGITAL:
        raise ErroDeMontagem(f"{quem}: o tom de sala que completa a cabeca esta em {tom:.1f} dB, silencio digital (limite {SILENCIO_DIGITAL:.0f} dB)")
    if abs(max(tom, tz.piso) - max(sala, tz.piso)) > tz.volume + 1e-6:
        raise ErroDeMontagem(f"{quem}: o tom de sala que completa a cabeca esta em {tom:.1f} dB e a sala em volta em {sala:.1f} dB; "
                             f"a diferenca passa de {tz.volume:.0f} dB (som.tom_de_sala.volume) e o volume nao casa")
    sala_d = max(degrau_da_sala(P, {**p, "tom": p["tom_antes"]}, mic), 10 ** (tz.piso / 20))
    q = P.pd.quadro
    a0 = (p["f0"] // 1) * (q.amostragem // q.fps) + i1
    fala = _degrau(np.asarray(mic[a0:a0 + larg + 8 * int(tz.janela_fala * q.amostragem)], dtype=np.float32) / 32768)
    d = np.abs(np.diff(x[max(0, i1 - 1):i1 + larg + 1]))
    peso = np.concatenate([rampa(larg), [1.0]])[len(rampa(larg)) + 1 - len(d):]
    aceitos = sala_d + peso * fala
    k = int(np.argmax(d / aceitos)) if len(d) else 0
    degrau, aceito = (float(d[k]), float(aceitos[k])) if len(d) else (0.0, sala_d)
    if degrau > aceito * tz.clique + 1e-9:
        raise ErroDeMontagem(f"{quem}: clique na emenda, um degrau de {degrau:.4f} entre duas amostras; a sala do original e a fala que entra ali aceitam {aceito:.4f} (som.tom_de_sala.clique)")
    return {"tom": tom, "sala": sala, "emenda": degrau, "aceito": aceito}
