CASAS = 2


def _menos(v, t0):
    return None if v is None else round(v - t0, CASAS)


def elemento(e, t0):
    novo = dict(e, t=_menos(e["t"], t0))
    if "fim" in e:
        novo["fim"] = _menos(e["fim"], t0)
    if "pulsos" in e:
        novo["pulsos"] = [_menos(v, t0) for v in e["pulsos"]]
    if "niveis" in e:
        novo["niveis"] = [[_menos(v, t0), n] for v, n in e["niveis"]]
    return novo


def janela(m, t0):
    return dict(m, a=_menos(m["a"], t0), b=_menos(m["b"], t0), els=[elemento(e, t0) for e in m["els"]])


def elementos(els, t0):
    return [elemento(e, t0) for e in els]
