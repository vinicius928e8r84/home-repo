from bisect import bisect_right

EPS = 1e-6


def trechos_da_saida(P):
    from scripts.video.montar.plano import plano
    from scripts.video.montar.velocidade import saida
    fps = P.pd.quadro.fps
    segs, _ = plano(P)
    return [(s["fonte"], s["f0"] / fps, (s["f0"] + s["n"]) / fps, saida(P, s["t"]), saida(P, s["t"] + s["n"] / fps)) for s in segs]


def _fora(seg, x):
    _, s0, s1, o0, o1 = seg
    return o0 + (x - s0) * (o1 - o0) / (s1 - s0)


def construir(velho, novo):
    pedacos = []
    for v in velho:
        for n in novo:
            if v[0] != n[0]:
                continue
            x0, x1 = max(v[1], n[1]), min(v[2], n[2])
            if x1 - x0 > EPS:
                pedacos.append((_fora(v, x0), _fora(v, x1), _fora(n, x0), _fora(n, x1)))
    pedacos.sort()
    return pedacos


def converter(pedacos, t):
    inicios = [p[0] for p in pedacos]
    i = bisect_right(inicios, t + EPS) - 1
    if i >= 0:
        a, b, a2, b2 = pedacos[i]
        if t <= b + EPS:
            return a2 + (min(t, b) - a) * (b2 - a2) / (b - a)
        return pedacos[i + 1][2] if i + 1 < len(pedacos) else b2
    return pedacos[0][2]


def cortes(pedacos, ate=None):
    out, fim = [], 0.0
    for a, b, _, _ in pedacos:
        if a - fim > 0.001:
            out.append((fim, a))
        fim = max(fim, b)
    if ate is not None and ate - fim > 0.001:
        out.append((fim, ate))
    return out


def janela(pedacos, a, b):
    return [(max(p[0], a), min(p[1], b), p) for p in pedacos if min(p[1], b) - max(p[0], a) > EPS]


def pecas_da_janela(pedacos, a, b):
    out = []
    for x0, x1, (pa, pb, qa, qb) in janela(pedacos, a, b):
        k = (qb - qa) / (pb - pa)
        out.append((x0 - a, x1 - a, k))
    return out


def filtro(pecas, fps=30):
    n = len(pecas)
    partes = [f"[0:v]split={n}" + "".join(f"[s{i}]" for i in range(n))] if n > 1 else []
    cadeias = []
    for i, (u0, u1, k) in enumerate(pecas):
        origem = f"[s{i}]" if n > 1 else "[0:v]"
        cadeias.append(f"{origem}trim=start={u0:.4f}:end={u1:.4f},setpts=(PTS-STARTPTS)*{k:.6f},fps={fps}[v{i}]")
    juntas = "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[o]" if n > 1 else "[v0]null[o]"
    return ";".join(partes + cadeias + [juntas])


def janelas_novas(janelas, pedacos):
    return {c: [converter(pedacos, a), converter(pedacos, b)] for c, (a, b) in janelas.items()}
