import numpy as np

from scripts.video.montar.base import dizer, mmss
from scripts.video.montar.tempo import inicio_das_cenas, palavras_em
from scripts.video.montar.texto import fim_de_frase


def quietos(db, lim, janela, minimo):
    a, b = janela
    i0, i1 = max(0, int(round(a * 100))), min(len(db), int(round(b * 100)))
    q, out, k = db[i0:i1] < lim, [], 0
    while k < len(q):
        if not q[k]:
            k += 1
            continue
        j = k
        while j < len(q) and q[j]:
            j += 1
        if (j - k) / 100 >= minimo:
            out.append(((i0 + k) / 100, (i0 + j) / 100))
        k = j
    return out


def _comeco(P, k, t, m):
    if k and P.trechos[k - 1]["emenda"] == ",":
        return t["inicio"]
    return max(m["ini_som"] - t["antes"], (m["som_antes"] + m["ini_som"]) / 2)


def _fim(P, k, t, m):
    if t["emenda"] == "," or t["fixa"] or m["colada"]:
        return t["fim"]
    rt = P.pd.ritmo
    extra = rt.fim_do_video if k == len(P.trechos) - 1 else rt.fim_de_cena if t["emenda"] == "#" else 0.0
    return max(min(m["fim_som"] + rt.folga + extra, m["som_depois"] - 0.02), m["fim_som"] + 0.02)


def _cortes_internos(P, t, m, janela):
    a, b = janela
    f, ws, rt = P.fontes[t["fonte"]], P.palavras_do(t), P.pd.ritmo
    cortes = []
    for qa, qb in quietos(f.db, f.limiar, (a + 0.05, min(m["fim_som"], b)), rt.pausa_longa):
        antes = [w for w in ws if w["s"] < qa + 0.05]
        if not (antes and fim_de_frase(antes[-1]["w"])):
            cortes.append((qa + rt.hesitacao_depois, qb - rt.hesitacao_antes, "h"))
        elif qb - qa > rt.folga + rt.pre + 0.03:
            cortes.append((qa + rt.folga, qb - rt.pre, "f"))
    return cortes


def _pecas_do_trecho(P, k, t):
    m, fps = P.medida(t), P.pd.quadro.fps
    a, b = _comeco(P, k, t, m), _fim(P, k, t, m)
    ini, lista = a, []
    for ca, cb, tipo in _cortes_internos(P, t, m, (a, b)):
        lista.append([ini, ca, tipo])
        ini = cb
    lista.append([ini, b, t["emenda"]])
    segs, f1 = [], 0
    for j, (s, e, tipo) in enumerate(lista):
        f0 = max(int(s * fps + 1e-6), f1 if j else 0)
        f1 = max(int(np.ceil(e * fps - 1e-6)), f0 + 1)
        segs.append({"k": k, "j": j, "cena": t["cena"], "fonte": t["fonte"], "f0": f0, "n": f1 - f0, "tela": t["tela"], "fim": tipo})
    return segs


def _troca_o_zoom(segs, i, tempos, rt):
    desde, resto = tempos
    s = segs[i]
    if i and s["j"] == 0:
        return True
    return bool(i and segs[i - 1]["fim"] == "f" and desde >= rt.min_plano and resto[(s["k"], s["j"])] >= rt.min_resto)


def _zoom_e_tempo(P, segs):
    fps, rt = P.pd.quadro.fps, P.pd.ritmo
    resto = {}
    for s in reversed(segs):
        resto[(s["k"], s["j"])] = s["n"] / fps + resto.get((s["k"], s["j"] + 1), 0.0)
    z, desde, t0 = 0, 0.0, 0.0
    for i, s in enumerate(segs):
        if _troca_o_zoom(segs, i, (desde, resto), rt):
            z, desde = z ^ 1, 0.0
        s["zoom"], s["t"] = P.telas[s["tela"]].get("zooms", P.pd.zoom.niveis)[z], t0
        desde += s["n"] / fps
        t0 += s["n"] / fps
    return t0


def _descrever(P, segs, total):
    rt = P.pd.ritmo
    vel = rt.velocidade
    dizer(f"{len(P.trechos)} trechos, {len(P.fontes)} originais, {len(segs)} pecas; {mmss(total)} antes de acelerar, {mmss(total / vel)} a {vel}x")
    hes, fr = sum(s["fim"] == "h" for s in segs), sum(s["fim"] == "f" for s in segs)
    dizer(f"pausas encurtadas dentro das tomadas: {hes} hesitacoes para {rt.hesitacao_depois + rt.hesitacao_antes:.2f} s e {fr} fins de frase para {rt.folga + rt.pre:.2f} s")
    ini = inicio_das_cenas(segs)
    cs = sorted(ini)
    for c, d in zip(cs, cs[1:] + [None]):
        fim = ini[d] if d else total
        n = sum(1 for t in P.trechos if t["cena"] == c)
        dizer(f"  cena {c:2d} {P.cenas[c]['nome']:28s} {mmss(ini[c] / vel)}  dura {mmss((fim - ini[c]) / vel)}  {n} tomadas")


def plano(P, falar=False):
    if getattr(P, "_plano", None):
        return P._plano
    from scripts.video.montar.cobertura import cobrir
    segs = []
    for k, t in enumerate(P.trechos):
        segs += _pecas_do_trecho(P, k, t)
    total = _zoom_e_tempo(P, segs)
    cobrir(P, segs)
    P._plano = (segs, total)
    if falar:
        _descrever(P, segs, total)
    return P._plano


def palavras_no_corte(P):
    return palavras_em(P, plano(P)[0])
