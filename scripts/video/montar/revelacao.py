from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.motion_plano import declarado
from scripts.video.montar.plano import palavras_no_corte, plano
from scripts.video.montar.tempo import alfa_do_elemento, deixa, inicio_das_cenas
from scripts.video.montar.velocidade import velocidade_em


def _quando(e, c, contexto):
    pal, ini, P = contexto
    pd = P.pd
    if e["na"] == "@inicio":
        return ini[c] + float(e.get("depois", 0.0)) * velocidade_em(P, ini[c])
    t = deixa(pal, c, e["na"], e.get("vez", 1))
    if t is None:
        return None
    t += float(e.get("depois", 0.0)) * velocidade_em(P, t) - pd.revelacao.adianto
    return t


def _elementos(c, r, contexto, erros):
    els = []
    for e in r["elementos"]:
        t = _quando(e, c, contexto)
        if t is None:
            erros.append(f"cena {c}: a deixa {e['na']!r} nao e dita no corte")
            continue
        els.append({"caixa": e["caixa"], "t": t, "alfa": alfa_do_elemento(e, contexto[2].pd.revelacao.apagado)})
    return els


def revelacoes(P):
    if getattr(P, "_rev", None) is not None:
        return P._rev
    segs, _ = plano(P)
    contexto = (palavras_no_corte(P), inicio_das_cenas(segs), P)
    out, erros = {}, []
    for c, cena in P.cenas.items():
        r = cena.get("revelar")
        if r and c in contexto[1]:
            out[c] = {"ref": r["referencia"], "els": _elementos(c, r, contexto, erros), "aprovado": declarado(r, f"revelação da cena {c}")}
    if erros:
        raise ErroDeMontagem("revelacao progressiva:\n  " + "\n  ".join(erros))
    P._rev = out
    return out
