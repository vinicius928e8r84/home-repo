from types import SimpleNamespace

from scripts.video.montar import desenho, motion
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.cobertura import _partir
from scripts.video.montar.tempo import deixa, deixa_fim, fim_das_cenas, inicio_das_cenas, palavras_em
from scripts.video.montar.velocidade import velocidade_em

DE_TEMPO = ("na", "vez", "depois", "fim", "sai", "pulsos", "niveis", "efeito", "dur", "x", "y", "centro")


def _borda_do_trecho(ctx, r, onde):
    meus = [s for s in ctx.segs if s["k"] == int(r["trecho"]) - 1]
    if not meus:
        raise ErroDeMontagem(f"motion {onde}: o trecho {r['trecho']} nao esta no corte")
    return meus[-1]["t"] + meus[-1]["n"] / ctx.pd.quadro.fps if r.get("fim") else meus[0]["t"]


def hora(ctx, ref, onde):
    r = {"na": ref} if isinstance(ref, str) else dict(ref)
    if "trecho" in r:
        t = _borda_do_trecho(ctx, r, onde)
        return t + float(r.get("depois", 0.0)) * velocidade_em(ctx.P, t)
    na = r["na"]
    if na == "@inicio":
        t = ctx.a
    elif na == "@fim":
        t = ctx.b
    else:
        t = (deixa_fim if r.get("fim") else deixa)(ctx.pal, ctx.cena, na, r.get("vez", 1))
        if t is None:
            raise ErroDeMontagem(f"motion {onde}: a deixa {na!r} nao e dita na cena {ctx.cena}")
    return t + float(r.get("depois", 0.0)) * velocidade_em(ctx.P, t)


def _ruins(ctx, refs, onde):
    ruins = []
    for ref in refs:
        try:
            hora(ctx, ref, onde)
        except ErroDeMontagem as erro:
            ruins.append(str(erro))
    return ruins


def _refs_do_elemento(e):
    deixa_do_elemento = {k: e[k] for k in ("na", "vez", "depois", "fim") if k in e}
    return [deixa_do_elemento, *([e["sai"]] if e.get("sai") else []), *e.get("pulsos", []), *[r for r, _ in e.get("niveis", [])]]


def _refs_da_janela(m):
    de, ate = m.get("de", "@inicio"), m.get("ate", "@fim")
    return [de, {"na": ate, "fim": True} if isinstance(ate, str) else {"fim": True, **ate}]


def _expandir(elementos):
    out = []
    for e in elementos:
        out += desenho.fileira(e) if e.get("tipo") == "etiquetas" else [e]
    return out


def _elemento(ctx, e, m, onde):
    mp = ctx.pd.motion
    efeito = e.get("efeito", "sobe")
    if efeito not in motion.EFEITOS:
        raise ErroDeMontagem(f"motion {onde}: efeito desconhecido {efeito!r}; os que existem: {', '.join(motion.EFEITOS)}")
    t = hora(ctx, {k: e[k] for k in ("na", "vez", "depois", "fim") if k in e}, onde) - (0.0 if e["na"].startswith("@") else mp.adianto)
    t = ctx.a if ctx.a - mp.adianto - 1e-6 <= t < ctx.a else t
    if not ctx.a - 1e-6 <= t <= ctx.b:
        raise ErroDeMontagem(f"motion {onde}: a deixa {e['na']!r} cai fora da janela do motion ({t:.2f} s; a janela vai de {ctx.a:.2f} a {ctx.b:.2f})")
    fim = hora(ctx, e["sai"], onde) if e.get("sai") else (None if m.get("painel") else ctx.b - mp.saida)
    return {"d": {k: v for k, v in e.items() if k not in DE_TEMPO}, "x": e["x"], "y": e["y"], "t": round(t, 4), "dur": e.get("dur", mp.duracao),
            "efeito": efeito, "fim": None if fim is None else round(fim, 4), "centro": bool(e.get("centro")),
            "pulsos": [round(hora(ctx, r, onde), 4) for r in e.get("pulsos", [])],
            "niveis": [[round(hora(ctx, r, onde), 4), float(v)] for r, v in e.get("niveis", [])]}


def _falada(ref):
    return not (isinstance(ref, dict) and "trecho" in ref) and (ref if isinstance(ref, str) else ref["na"]) not in ("@inicio", "@fim")


def _janela(ctx, m, onde, limites):
    ini, fim = limites
    fps, mp = ctx.pd.quadro.fps, ctx.pd.motion
    ctx.a, ctx.b = ini.get(ctx.cena), fim.get(ctx.cena)
    if ctx.a is None:
        raise ErroDeMontagem(f"motion {onde}: a cena {ctx.cena} nao esta no corte")
    de, ate = m.get("de", "@inicio"), m.get("ate", "@fim")
    a = hora(ctx, de, onde) - (float(m.get("antes", mp.antes)) if _falada(de) else 0.0)
    ref = {"na": ate, "fim": True} if isinstance(ate, str) else {"fim": True, **ate}
    b = hora(ctx, ref, onde) + (float(m.get("folga", mp.depois)) if _falada(ate) else 0.0)
    return round(a * fps) / fps, round(b * fps) / fps


def declarado(m, onde):
    valor = m.get("aprovado")
    if valor is None:
        return None
    lista, _, id_ = str(valor).partition("/")
    if not isinstance(valor, str) or lista not in ("animacoes", "visuais") or not id_:
        raise ErroDeMontagem(f"motion {onde}: aprovado precisa ser lista/id, com lista em animacoes ou visuais (veio {valor!r})")
    return valor


def resolver(P, m, contexto):
    pal, ini, fim, segs = contexto
    onde = m.get("nome") or f"da cena {m['cena']}"
    ctx = SimpleNamespace(pal=pal, cena=int(m["cena"]), P=P, pd=P.pd, a=None, b=None, segs=segs)
    ctx.a, ctx.b = ini.get(ctx.cena), fim.get(ctx.cena)
    if ctx.a is None:
        raise ErroDeMontagem(f"motion {onde}: a cena {ctx.cena} nao esta no corte")
    erros = _ruins(ctx, _refs_da_janela(m), onde)
    if not erros:
        ctx.a, ctx.b = _janela(ctx, m, onde, (ini, fim))
        if ctx.b <= ctx.a:
            erros.append(f"motion {onde}: a janela acaba antes de comecar ({ctx.a:.2f} a {ctx.b:.2f})")
    janela_ok, els = not erros, []
    for e in _expandir(m.get("elementos", [])):
        ruins = _ruins(ctx, _refs_do_elemento(e), onde)
        erros += ruins
        if ruins or not janela_ok:
            continue
        try:
            els.append(_elemento(ctx, e, m, onde))
        except ErroDeMontagem as erro:
            erros.append(str(erro))
    if erros:
        raise ErroDeMontagem("\n".join(erros))
    return {"nome": onde, "aprovado": declarado(m, onde), "cena": ctx.cena, "a": ctx.a, "b": ctx.b, "painel": m.get("painel"), "fundo": m.get("fundo", list(motion.CORES["fundo"])),
            "ancora": m.get("ancora"), "tela": m.get("tela"), "imagem": m.get("imagem"), "furo": m.get("furo_margem", [140, 30]), "fundido": float(m.get("fundido", 0.0)), "els": els}


def _partir_nas_bordas(segs, m, fps):
    i = 0
    while i < len(segs):
        for borda in (m["a"], m["b"]):
            _partir(segs, i, borda, fps)
        i += 1


def _marcar_um(s, mi, m, fps):
    a, b = s["t"], s["t"] + s["n"] / fps
    if a >= m["b"] - 1e-6 or b <= m["a"] + 1e-6:
        return
    if s.get("cob") is not None:
        raise ErroDeMontagem(f"motion {m['nome']}: cai em cima de um mapa em tela cheia (cobertura) na cena {s['cena']}")
    s.setdefault("mot", []).append(mi)
    if m["tela"] and m["a"] - 1e-6 <= a and b <= m["b"] + 1e-6:
        s["tela"] = m["tela"]


def _marcar(P, segs):
    fps = P.pd.quadro.fps
    for m in P.motions:
        if m["tela"] or m["painel"]:
            _partir_nas_bordas(segs, m, fps)
    for s in segs:
        for mi, m in enumerate(P.motions):
            _marcar_um(s, mi, m, fps)


def _resolver_todos(P, pedidos, contexto):
    feitos, erros = [], []
    for m in pedidos:
        try:
            feitos.append(resolver(P, m, contexto))
        except ErroDeMontagem as erro:
            erros += str(erro).splitlines()
    if len(erros) == 1:
        raise ErroDeMontagem(erros[0])
    if erros:
        raise ErroDeMontagem(f"{len(erros)} erros nos motions, todos de uma vez:\n" + "\n".join(f"  - {e}" for e in erros))
    return feitos


def animar(P, segs):
    P.motions = []
    pedidos = P.cfg.get("motions", [])
    if not pedidos:
        return
    fps = P.pd.quadro.fps
    contexto = (palavras_em(P, segs), inicio_das_cenas(segs), fim_das_cenas(segs, fps), segs)
    P.motions = _resolver_todos(P, pedidos, contexto)
    _marcar(P, segs)


def eventos(m):
    ts = [m["a"]]
    for e in m["els"]:
        ts += [e["t"], *e["pulsos"], *[t for t, _ in e["niveis"]]]
        if e["fim"] is not None:
            ts.append(e["fim"])
    return sorted(t for t in ts if m["a"] - 1e-6 <= t <= m["b"] + 1e-6)


def tem_video(m):
    return any(e["d"].get("tipo") == "video" for e in m["els"])
