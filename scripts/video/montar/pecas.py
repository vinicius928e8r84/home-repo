from scripts.video.montar.base import mmss
from scripts.video.montar.parado import maior_parada, sem_dono, vaos_do_trecho
from scripts.video.montar.plano import plano
from scripts.video.montar.proposta_motion import texto_da_proposta
from scripts.video.montar.revelacao import revelacoes
from scripts.video.montar.velocidade import duracao, saida


def ultimas_pecas(P):
    minimo = P.pd.regras.ultima_peca
    viol = []
    for m in P.motions:
        if not m["els"]:
            continue
        e = max(m["els"], key=lambda e: e["t"])
        dura = duracao(P, e["t"], m["b"] if e["fim"] is None else e["fim"])
        if dura < minimo - 1e-6:
            viol.append(f"motion {m['nome']}: a última peça fica {dura:.2f} s em tela (o mínimo é {minimo:.1f} s)")
    return viol


def motion_cheio(P, segs):
    fps, teto = P.pd.quadro.fps, P.pd.regras.motion_cheio
    cena, cheio = {}, {}
    for s in segs:
        cena[s["cena"]] = cena.get(s["cena"], 0.0) + s["n"] / fps
        if any(P.motions[i]["painel"] and not P.motions[i].get("imagem") for i in s.get("mot", [])):
            cheio[s["cena"]] = cheio.get(s["cena"], 0.0) + s["n"] / fps
    partes = {c: cheio[c] / cena[c] for c in sorted(cheio)}
    viol = [f"cena {c}: o motion em tela cheia toma {p:.0%} da cena (o teto é {teto:.0%})" for c, p in partes.items() if p > teto + 1e-6]
    return viol, partes


def _pecas_novas(P, s, rev):
    ts = [e["t"] for e in rev.get(s["cena"], {}).get("els", [])]
    for i in s.get("mot", []):
        ts += [e["t"] for e in P.motions[i]["els"]]
    return ts


def trechos_de_mapa(P, segs):
    fps, rev, runs, cena = P.pd.quadro.fps, revelacoes(P), [], None
    for s in segs:
        if P.telas[P.trechos[s["k"]]["tela"]].get("zoom") != "dono" or sem_dono(P, s):
            continue
        a, b = s["t"], s["t"] + s["n"] / fps
        if runs and abs(runs[-1]["b"] - a) < 1e-6:
            runs[-1]["b"] = b
        else:
            runs.append({"a": a, "b": b, "cena": s["cena"], "ts": []})
        runs[-1]["ts"] += _pecas_novas(P, s, rev) + ([a] if s["cena"] != cena else [])
        cena = s["cena"]
    return runs


def paradas_longas(P, run):
    return [(a, b) for _, a, b in vaos_do_trecho(run) if duracao(P, a, b) > P.pd.regras.mapa_sem_peca + 1e-6]


def mapa_sem_peca(P, segs):
    teto = P.pd.regras.mapa_sem_peca
    viol, maior = [], (0.0, 0.0, 0.0)
    for run in trechos_de_mapa(P, segs):
        _, a, b = maior_parada(run, P)
        maior = max(maior, (b - a, a, b))
        viol += [f"mapa com o dono no canto: {duracao(P, a, b):.1f} s sem peça nova, de {mmss(saida(P, a))} a {mmss(saida(P, b))} (o limite é {teto:.0f} s)" for a, b in paradas_longas(P, run)]
    return viol, maior


def buracos_do_mapa(P, segs):
    fps, achados = P.pd.quadro.fps, []
    for run in trechos_de_mapa(P, segs):
        for a, b in paradas_longas(P, run):
            cena = next((s["cena"] for s in segs if s["t"] - 1e-6 <= a < s["t"] + s["n"] / fps), run["cena"])
            achados.append({"cena": cena, "a": a, "b": b})
    return achados


def regra_pecas(P):
    segs, _ = plano(P)
    rg = P.pd.regras
    v_mapa, (dur, a, b) = mapa_sem_peca(P, segs)
    v_cheio, partes = motion_cheio(P, segs)
    dur = duracao(P, a, b)
    linhas = [f"- Maior espera no mapa com o dono no canto: {dur:.1f} s, de {mmss(saida(P, a))} a {mmss(saida(P, b))} (limite `regras.mapa_sem_peca`: {rg.mapa_sem_peca:.0f} s).",
              f"- Motions: {len(P.motions)}; a última peça de cada um fica pelo menos {rg.ultima_peca:.1f} s em tela (`regras.ultima_peca`).",
              "- Motion em tela cheia por cena (teto `regras.motion_cheio`): " + ("; ".join(f"cena {c}, {p:.0%}" for c, p in partes.items()) or "nenhum") + "."]
    linhas += texto_da_proposta(P, segs, buracos_do_mapa(P, segs)) if v_mapa else []
    return v_mapa + ultimas_pecas(P) + v_cheio, linhas
