from scripts.video.montar import chave_do_mapa
from scripts.video.montar.base import mmss
from scripts.video.montar.mapa_pronto import hora_no_clipe
from scripts.video.montar.plano import plano
from scripts.video.montar.velocidade import duracao, saida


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


def _do_mapa_pronto(P, s):
    mapa, fps = P.cenas[s["cena"]]["mapa"], P.pd.quadro.fps
    de = s["f0"] / fps
    ts = chave_do_mapa.entradas_no_trecho(P, s)
    for i in range(int(s["n"] / fps) + 1):
        if i == 0 or hora_no_clipe(mapa, de + i) != hora_no_clipe(mapa, de + i - 1):
            ts.append(s["t"] + i)
    return ts


def _mudancas(P, s):
    ts = []
    if s.get("cob") is not None:
        ts += [e["t"] for e in P.coberturas[s["cob"]]["els"]]
        if P.coberturas[s["cob"]].get("do_mapa"):
            ts += _do_mapa_pronto(P, s)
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


def vaos_do_trecho(run):
    ts = sorted({run["a"], run["b"], *[t for t in run["ts"] if run["a"] < t < run["b"]]})
    return [(b - a, a, b) for a, b in zip(ts, ts[1:])]


def maior_parada(run, P=None):
    vaos = vaos_do_trecho(run)
    chave = (lambda v: duracao(P, v[1], v[2])) if P is not None else None
    return max(vaos, key=chave, default=(0.0, run["a"], run["b"]))


def regra_parado(P):
    segs, _ = plano(P)
    limite = P.pd.regras.parado_sem_dono
    viol, linhas = [], ["| Cena | Sem o dono (vídeo final) | Dura | Maior parada | |", "|---|---|---|---|---|"]
    for run in trechos_sem_dono(P, segs):
        _, a, b = maior_parada(run, P)
        dur = duracao(P, a, b)
        ok = dur <= limite + 1e-6
        if not ok:
            viol.append(f"cena {run['cena']}: {dur:.1f} s de imagem parada sem o dono, de {mmss(saida(P, a))} a {mmss(saida(P, b))} (o limite é {limite:.0f} s)")
        linhas.append(f"| {run['cena']} | {mmss(saida(P, run['a']))} – {mmss(saida(P, run['b']))} | {duracao(P, run['a'], run['b']):.1f} s | {dur:.1f} s, de {mmss(saida(P, a))} a {mmss(saida(P, b))} | "
                      f"{'certo' if ok else '**parada demais**'} |")
    return viol, linhas
