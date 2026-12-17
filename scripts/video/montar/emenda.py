import numpy as np

from scripts.video.montar.base import ErroDeMontagem


def borda_do_tom(P, p, n):
    sr, fps = P.pd.quadro.amostragem, P.pd.quadro.fps
    i0 = max(0, int(round((p["tom"] - p["f0"] / fps) * sr)))
    return i0, min(int(P.pd.som.tom_de_sala.transicao * sr), i0, n)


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


def _pior_degrau(P, x, i0, larg):
    k0, b = max(1, i0 - larg), min(len(x), i0 + 3)
    sala = max(_degrau(x[b - 1:]), 10 ** (P.pd.som.tom_de_sala.piso / 20))
    if b <= k0:
        return 0.0, sala
    peso = np.concatenate([1 - rampa(larg), np.zeros(3)])[np.arange(k0, b) - (i0 - larg)]
    aceito = sala + peso * _degrau(x[:k0])
    d = np.abs(np.diff(x[k0 - 1:b]))
    k = int(np.argmax(d / aceito))
    return float(d[k]), float(aceito[k])


def medir(P, p, x):
    i0, larg = borda_do_tom(P, p, len(x))
    emenda, aceito = _pior_degrau(P, x, i0, larg)
    return {"tom": _nivel(x[i0:]), "sala": sala_em_volta(P.fontes[p["fonte"]], p["tom"], P.pd.som.tom_de_sala.raios[0]),
            "emenda": emenda, "aceito": aceito}


def conferir_recorte(P, p, x):
    m, tz = medir(P, p, x), P.pd.som.tom_de_sala
    quem = f"trecho {p['k'] + 1}, recorte por dentro"
    if m["sala"] is None:
        raise ErroDeMontagem(f"{quem}: nao ha silencio do original perto do recorte para comparar o volume do tom de sala")
    if abs(max(m["tom"], tz.piso) - max(m["sala"], tz.piso)) > tz.volume + 1e-6:
        raise ErroDeMontagem(f"{quem}: o tom de sala que completa a folga esta em {m['tom']:.1f} dB e a sala em volta em {m['sala']:.1f} dB; "
                             f"a diferenca passa de {tz.volume:.0f} dB (som.tom_de_sala.volume) e o volume nao casa")
    if m["emenda"] > m["aceito"] * tz.clique + 1e-9:
        raise ErroDeMontagem(f"{quem}: clique na emenda, um degrau de {m['emenda']:.4f} entre duas amostras; a sala em volta e a fala que some ali "
                             f"aceitam {m['aceito']:.4f} (som.tom_de_sala.clique)")
    return m
