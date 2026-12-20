from scripts.video.montar import estalo


def _indice(segundos, n):
    return max(0, min(n - 1, int(round(segundos * 100))))


def _recuar_ate_o_som(db, lim, i):
    while i > 0 and db[i] < lim:
        i -= 1
    return i


def _avancar_ate_o_som(db, lim, i):
    while i < len(db) - 1 and db[i] < lim:
        i += 1
    return i


def _ultimo_som_adiante(db, lim, i):
    ult, k, quieto = i, i, 0
    while k < len(db) and quieto < 12:
        if db[k] < lim:
            quieto += 1
        else:
            quieto, ult = 0, k
        k += 1
    return ult


def _primeiro_som_atras(db, lim, i):
    pri, k, quieto = i, i, 0
    while k > 0 and quieto < 10:
        if db[k] < lim:
            quieto += 1
        else:
            quieto, pri = 0, k
        k -= 1
    return pri


def _referencia_do_fim(t, ws):
    if t["fala_fim"] is not None:
        return t["fala_fim"]
    return min(ws[-1]["e"], t["fim"]) if ws else t["fim"]


def _ultimo_som_dado(db, lim, t):
    n = len(db)
    i = _indice(float(t["fala_fim"]), n)
    while i < n - 1 and db[i] >= lim and db[i + 1] >= lim:
        i += 1
    return _recuar_ate_o_som(db, lim, i)


def _ultimo_som(db, lim, t, ws):
    if t.get("recorte"):
        return _indice(float(t["fala_fim"]), len(db)) - 1, False
    if t["fala_fim"] is not None:
        return _ultimo_som_dado(db, lim, t), False
    i = _indice(_referencia_do_fim(t, ws) - 0.15, len(db))
    if db[i] < lim:
        return _recuar_ate_o_som(db, lim, i), False
    ult = _ultimo_som_adiante(db, lim, i)
    teto = max(ws[-1]["e"] if ws else 0, t["fim"]) + 0.40
    if (ult + 1) / 100 > teto:
        return int(round(t["fim"] * 100)) - 1, True
    return ult, False


def _som_firme(db, lim, k, janela):
    a, b = janela
    return db[k] >= lim and int((db[max(0, a):b] >= lim).sum()) >= 3


def fim_da_fala(db, lim, t, ws):
    n = len(db)
    ult, colada = _ultimo_som(db, lim, t, ws)
    k = ult + 1
    while k < n and not _som_firme(db, lim, k, (k, k + 6)):
        k += 1
    som_depois = k / 100 if k < n else n / 100 + 4.0
    return (ult + 1) / 100, som_depois, colada


def _primeiro_som(db, lim, t, ws):
    ref = max(ws[0]["s"], t["inicio"]) if ws else t["inicio"]
    i = _indice(ref + 0.10, len(db))
    pri = _avancar_ate_o_som(db, lim, i) if db[i] < lim else _primeiro_som_atras(db, lim, i)
    fixo = t["inicio_fixo"] or pri / 100 < min(ws[0]["s"] if ws else 1e9, t["inicio"]) - 0.40
    if fixo:
        pri = _avancar_ate_o_som(db, lim, _indice(t["inicio"], len(db)))
    return pri, fixo


def inicio_da_fala(db, lim, t, ws):
    pri, fixo = _primeiro_som(db, lim, t, ws)
    k = pri - 1
    while k > 0 and not _som_firme(db, lim, k, (k - 5, k + 1)):
        k -= 1
    return pri / 100, (k + 1) / 100 if k > 0 else -4.0, fixo


def medir_trecho(db, lim, t, ws):
    fim_som, som_depois, colada = fim_da_fala(db, lim, t, ws)
    ini_som, som_antes, ini_fixo = inicio_da_fala(db, lim, t, ws)
    v = None if ini_fixo else estalo.vale(db, ini_som, estalo.forte_do(db, lim, (t["inicio"], t["fim"])), ws[0] if ws else None)
    if v:
        ini_som = som_antes = v[1]
    return {"ini_som": ini_som, "fim_som": fim_som, "som_antes": som_antes, "som_depois": som_depois, "colada": colada, "ini_fixo": ini_fixo}
