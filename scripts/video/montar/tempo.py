from scripts.video.montar.base import ErroDeMontagem, norm


def no_corte(segs, k, s, fps):
    meus = [p for p in segs if p["k"] == k]
    for p in meus:
        if s < (p["f0"] + p["n"]) / fps:
            return p["t"] + max(0.0, s - p["f0"] / fps)
    return meus[-1]["t"] + meus[-1]["n"] / fps


def palavras_em(P, segs):
    fps = P.pd.quadro.fps
    out = []
    for t in P.trechos:
        for w in P.palavras_do(t):
            a = no_corte(segs, t["i"], w["s"], fps)
            out.append({"t": a, "e": max(a + 0.05, no_corte(segs, t["i"], w["e"], fps)), "w": w["w"], "k": t["i"], "cena": t["cena"]})
    return out


def _achar(pal, cena, frase, vez):
    alvo = [norm(x) for x in frase.split() if norm(x)]
    ws = [w for w in pal if w["cena"] == cena and norm(w["w"])]
    seq = [norm(w["w"]) for w in ws]
    for i in range(len(seq) - len(alvo) + 1):
        if seq[i:i + len(alvo)] == alvo:
            vez -= 1
            if vez == 0:
                return ws[i], ws[i + len(alvo) - 1]
    return None


def deixa(pal, cena, frase, vez=1):
    achou = _achar(pal, cena, frase, vez)
    return None if achou is None else achou[0]["t"]


def deixa_fim(pal, cena, frase, vez=1):
    achou = _achar(pal, cena, frase, vez)
    return None if achou is None else achou[1]["e"]


def inicio_das_cenas(segs):
    ini = {}
    for s in segs:
        ini.setdefault(s["cena"], s["t"])
    return ini


def fim_das_cenas(segs, fps):
    fim = {}
    for s in segs:
        fim[s["cena"]] = s["t"] + s["n"] / fps
    return fim


def alfa_do_elemento(e, apagado):
    return 1.0 if e.get("antes", "oculto") == "oculto" else 1.0 - apagado


def janela_da_cobertura(pal, c, fim_cena, pd):
    a = deixa(pal, c["cena"], c["de"], c.get("vez", 1))
    b = deixa_fim(pal, c["cena"], c["ate"], c.get("vez_ate", 1)) if c.get("ate") else fim_cena.get(c["cena"])
    if a is None or b is None:
        raise ErroDeMontagem(f"mapa em tela cheia: a deixa {c['de']!r} ou {c.get('ate')!r} nao e dita na cena {c['cena']}")
    fps, z = pd.quadro.fps, pd.zoom
    return round((a - z.cobertura_antes) * fps) / fps, round((b + z.cobertura_depois) * fps) / fps
