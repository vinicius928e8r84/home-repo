import json

import numpy as np

from scripts.video.montar.base import mmss
from scripts.video.montar.imagem import quadro_rgb
from scripts.video.montar.plano import plano
from scripts.video.montar.velocidade import saida


def _nota_da_tela(q, pv, quarto):
    x0, y0, x1, y1 = [v // quarto for v in pv.get("caixa", [100, 120, 1300, 700])]
    return float((np.abs(q[y0:y1, x0:x1].astype(int) - np.array(pv["rgb"])).max(axis=2) <= pv.get("tol", 2)).mean())


def _vista_em(P, t, s, provas):
    q = quadro_rgb(P.pd, P.fontes[t["fonte"]].video, s, (P.pd.quadro.largura // 4, P.pd.quadro.altura // 4))
    if q is None:
        return None
    notas = {n: _nota_da_tela(q, pv, 4) for n, pv in provas.items()}
    n = max(notas, key=notas.get)
    return [round(s, 2), n if notas[n] >= provas[n].get("min", 0.3) else "?", round(notas[n], 2)]


def tela_vista(P, t):
    cache = P.trab / "telas-vistas.json"
    P._vistas = getattr(P, "_vistas", None) or (json.loads(cache.read_text()) if cache.exists() else {})
    ch = f"{t['fonte']}:{t['inicio']:.2f}:{t['fim']:.2f}"
    provas = {n: x["prova"] for n, x in P.telas.items() if x.get("prova")}
    if ch in P._vistas or not provas:
        return P._vistas.get(ch, [])
    pontos = (t["inicio"] + 0.3, (t["inicio"] + t["fim"]) / 2, t["fim"] - 0.3)
    out = [v for v in (_vista_em(P, t, s, provas) for s in pontos) if v is not None]
    P._vistas[ch] = out
    P.trab.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(P._vistas, indent=1), encoding="utf-8")
    return out


def _violacoes_da_imagem(P):
    viol = []
    for t in P.trechos:
        for s, visto, _ in tela_vista(P, t):
            if visto != t["tela"] and (P.telas[t["tela"]].get("prova") or visto != "?"):
                viol.append(f"trecho {t['i'] + 1} (cena {t['cena']}, `{P.fontes[t['fonte']].video.name}` {mmss(s)}): a lista diz tela “{t['tela']}”, a imagem mostra “{visto}”")
    return viol


def _sequencia_da_cena(P, segs, c):
    seq = []
    for s in segs:
        nome = P.telas[s["tela"]].get("conta_como", s["tela"])
        if s["cena"] == c and (not seq or seq[-1][0] != nome):
            seq.append((nome, s["t"], s["k"]))
    return seq


def _onde_trocou(P, seq, mostra, pede):
    k = next((i for i, (a, b) in enumerate(zip(mostra, pede)) if a != b), min(len(mostra), len(pede)))
    return f"a partir do trecho {seq[k][2] + 1}, em {mmss(saida(P, seq[k][1]))}" if k < len(seq) else "falta a última tela do roteiro"


def regra_telas(P):
    segs, _ = plano(P)
    viol, linhas = _violacoes_da_imagem(P), ["| Cena | O roteiro pede | O corte mostra | |", "|---|---|---|---|"]
    for c in sorted({s["cena"] for s in segs}):
        seq = _sequencia_da_cena(P, segs, c)
        pede = P.cenas[c].get("telas")
        mostra = [x[0] for x in seq]
        ok = pede is None or mostra == pede
        if not ok:
            viol.append(f"cena {c} ({P.cenas[c]['nome']}): o roteiro pede {' → '.join(pede)}; o corte mostra {' → '.join(mostra)} ({_onde_trocou(P, seq, mostra, pede)})")
        linhas.append(f"| {c}. {P.cenas[c]['nome']} | {' → '.join(pede) if pede else 'não declarado'} | {' → '.join(mostra)} | {'certo' if ok else '**troca fora do roteiro**'} |")
    return viol, linhas
