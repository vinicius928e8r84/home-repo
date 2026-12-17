from scripts.video.conferir.base import LIMITES
from scripts.video.montar.plano import plano
from scripts.video.montar.tempo import inicio_das_cenas


def enxerto_de_tom(seg, fps):
    if "tom" not in seg:
        return None
    return max(0.0, (seg["f0"] + seg["n"]) / fps - seg["tom"])


def trechos_no_video(P):
    segs, _ = plano(P)
    R, fps = P.relogio, P.pd.quadro.fps
    por = {}
    for s in segs:
        por.setdefault(s["k"], []).append(s)
    saida = []
    for k, ss in sorted(por.items()):
        t = P.trechos[k]
        prox = P.trechos[k + 1] if k + 1 < len(P.trechos) else None
        saida.append({
            "continua": prox is not None and prox["fonte"] == t["fonte"] and "tom" not in ss[-1] and abs(prox["inicio"] - t["fim"]) < LIMITES["bordas"]["continua_s"],
            "k": k, "num": k + 1, "cena": t["cena"], "emenda": t["emenda"], "tela": t["tela"], "texto": t["texto"],
            "t0": R.saida(ss[0]["t"]), "t1": R.saida(ss[-1]["t"] + ss[-1]["n"] / fps), "vel": R.vel(ss[0]["t"]), "pre_plano": ss[0].get("pre"),
            "gravado_depois": ss[-1].get("gravado"), "gravado_antes": ss[0].get("gravado_antes"), "enxerto": enxerto_de_tom(ss[-1], fps),
            "internos": [(R.saida(s["t"]), ss[j]["fim"]) for j, s in enumerate(ss[1:])],
            "inicio_de_cena": k == 0 or P.trechos[k - 1]["cena"] != t["cena"],
        })
    return saida


def trocas_de_cena(P):
    segs, _ = plano(P)
    ini = inicio_das_cenas(segs)
    return [P.relogio.saida(ini[c]) for c in sorted(ini)[1:]]


def pecas_no_video(P):
    segs, _ = plano(P)
    R, fps = P.relogio, P.pd.quadro.fps
    return [{**s, "v0": R.saida(s["t"]), "v1": R.saida(s["t"] + s["n"] / fps), "vel": R.vel(s["t"])} for s in segs]
