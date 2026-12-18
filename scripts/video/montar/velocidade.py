from bisect import bisect_right

from scripts.video.montar.plano import plano


def _de_cada_trecho(P):
    base = P.pd.ritmo.velocidade
    return [float(t.get("velocidade", base)) for t in getattr(P, "trechos", [])] or [base]


def uniforme(P):
    vs = set(_de_cada_trecho(P))
    return vs.pop() if len(vs) == 1 else None


def _fatias(P):
    guardado = getattr(P, "_fatias_de_velocidade", None)
    if guardado is not None:
        return guardado
    segs, _ = plano(P)
    fps, base = P.pd.quadro.fps, P.pd.ritmo.velocidade
    de, vel, saida, acc = [], [], [], 0.0
    for s in segs:
        v = float(P.trechos[s["k"]].get("velocidade", base))
        de.append(s["t"])
        vel.append(v)
        saida.append(acc)
        acc += s["n"] / fps / v
    P._fatias_de_velocidade = (de, vel, saida)
    return P._fatias_de_velocidade


def velocidade_em(P, t):
    u = uniforme(P)
    if u is not None:
        return u
    de, vel, _ = _fatias(P)
    return vel[max(0, bisect_right(de, t) - 1)]


def saida(P, t):
    u = uniforme(P)
    if u is not None:
        return t / u
    de, vel, na_saida = _fatias(P)
    i = max(0, bisect_right(de, t) - 1)
    return na_saida[i] + (t - de[i]) / vel[i]


def duracao(P, a, b):
    return saida(P, b) - saida(P, a)


def corridas(P, usar):
    base = P.pd.ritmo.velocidade
    out, n = [], 0
    for p in usar:
        v = float(P.trechos[p["k"]].get("velocidade", base))
        if not out or out[-1]["v"] != v:
            out.append({"v": v, "t": p["t"], "n0": n})
        n += p["n"]
    return out


def setpts_da_saida(P, usar):
    fps = P.pd.quadro.fps
    cor = corridas(P, usar)
    expr = ""
    for c in cor:
        parte = f"({saida(P, c['t']):.6f}+(N-{c['n0']})/({fps}*{c['v']}))/TB"
        expr = parte if not expr else f"if(gte(N,{c['n0']}),{parte},{expr})"
    return f"setpts='{expr}'"


def atempos_da_voz(P, segs, amostras, sr):
    cor = corridas(P, segs)
    pontos = [round(c["t"] * sr) for c in cor] + [amostras]
    return [(a, b, c["v"]) for a, b, c in zip(pontos, pontos[1:], cor)]


def filtro_de_voz(P, segs, amostras):
    tratar, sr = P.pd.som.tratar, P.pd.quadro.amostragem
    fatias = atempos_da_voz(P, segs, amostras, sr)
    partes = [f"[0:a]{tratar},asplit={len(fatias)}" + "".join(f"[s{i}]" for i in range(len(fatias)))]
    partes += [f"[s{i}]atrim=start_sample={a}:end_sample={b},asetpts=PTS-STARTPTS,atempo={v},apad=whole_len={round((b - a) / v)},atrim=end_sample={round((b - a) / v)},asetpts=PTS-STARTPTS[a{i}]" for i, (a, b, v) in enumerate(fatias)]
    partes.append("".join(f"[a{i}]" for i in range(len(fatias))) + f"concat=n={len(fatias)}:v=0:a=1[o]")
    return ";".join(partes)
