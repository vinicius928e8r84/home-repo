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


def medir(P, p, x):
    i0, larg = borda_do_tom(P, p, len(x))
    a, b = max(0, i0 - larg - 1), min(len(x), i0 + 2)
    return {"tom": _nivel(x[i0:]), "sala": sala_em_volta(P.fontes[p["fonte"]], p["tom"], P.pd.som.tom_de_sala.raios[0]),
            "emenda": _degrau(x[a:b]), "natural": max(_degrau(x[:a + 1]), _degrau(x[b - 1:]))}


def conferir_recorte(P, p, x):
    m, tz = medir(P, p, x), P.pd.som.tom_de_sala
    quem = f"trecho {p['k'] + 1}, recorte por dentro"
    if m["sala"] is None:
        raise ErroDeMontagem(f"{quem}: nao ha silencio do original perto do recorte para comparar o volume do tom de sala")
    if abs(max(m["tom"], tz.piso) - max(m["sala"], tz.piso)) > tz.volume + 1e-6:
        raise ErroDeMontagem(f"{quem}: o tom de sala que completa a folga esta em {m['tom']:.1f} dB e a sala em volta em {m['sala']:.1f} dB; "
                             f"a diferenca passa de {tz.volume:.0f} dB (som.tom_de_sala.volume) e o volume nao casa")
    if m["emenda"] > m["natural"] * tz.clique + 1e-9:
        raise ErroDeMontagem(f"{quem}: clique na emenda, um degrau de {m['emenda']:.4f} entre duas amostras; o maior do resto da peca e "
                             f"{m['natural']:.4f} (som.tom_de_sala.clique)")
    return m
