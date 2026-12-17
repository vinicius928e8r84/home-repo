from scripts.video.montar.base import mmss
from scripts.video.montar.plano import plano


def sem_dono(P, s):
    if s.get("cob") is not None:
        return True
    com_dono = P.telas[P.trechos[s["k"]]["tela"]].get("zoom") == "dono"
    paineis = [P.motions[i]["painel"] for i in s.get("mot", []) if P.motions[i]["painel"]]
    return any(p != "dono" or not com_dono for p in paineis)


def _do_motion(m):
    ts = []
    for e in m["els"]:
        fim = e["fim"] if e["fim"] is not None else m["b"]
        ts += [e["t"], fim, *e["pulsos"], *[t for t, _ in e["niveis"]]]
        if e["d"].get("tipo") == "video":
            ts += [e["t"] + i for i in range(int(max(0.0, fim - e["t"])) + 1)]
    return ts


def _mudancas(P, s):
    ts = []
    if s.get("cob") is not None:
        ts += [e["t"] for e in P.coberturas[s["cob"]]["els"]]
    for i in s.get("mot", []):
        ts += _do_motion(P.motions[i])
    return ts


def trechos_sem_dono(P, segs):
    fps, runs = P.pd.quadro.fps, []
    for s in segs:
        if not sem_dono(P, s):
            continue
        a, b = s["t"], s["t"] + s["n"] / fps
        if runs and abs(runs[-1]["b"] - a) < 1e-6:
            runs[-1]["b"] = b
        else:
            runs.append({"a": a, "b": b, "cena": s["cena"], "ts": []})
        runs[-1]["ts"] += _mudancas(P, s)
    return runs


def maior_parada(run):
    ts = sorted({run["a"], run["b"], *[t for t in run["ts"] if run["a"] < t < run["b"]]})
    return max(((b - a, a, b) for a, b in zip(ts, ts[1:])), default=(0.0, run["a"], run["b"]))


def regra_parado(P):
    segs, _ = plano(P)
    vel, limite = P.pd.ritmo.velocidade, P.pd.regras.parado_sem_dono
    viol, linhas = [], ["| Cena | Sem o dono (vídeo final) | Dura | Maior parada | |", "|---|---|---|---|---|"]
    for run in trechos_sem_dono(P, segs):
        dur, a, b = maior_parada(run)
        ok = dur / vel <= limite + 1e-6
        if not ok:
            viol.append(f"cena {run['cena']}: {dur / vel:.1f} s de imagem parada sem o dono, de {mmss(a / vel)} a {mmss(b / vel)} (o limite é {limite:.0f} s)")
        linhas.append(f"| {run['cena']} | {mmss(run['a'] / vel)} – {mmss(run['b'] / vel)} | {(run['b'] - run['a']) / vel:.1f} s | {dur / vel:.1f} s, de {mmss(a / vel)} a {mmss(b / vel)} | "
                      f"{'certo' if ok else '**parada demais**'} |")
    return viol, linhas
