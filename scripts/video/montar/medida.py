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


def _ultimo_som(db, lim, t, ws):
    i = _indice(_referencia_do_fim(t, ws) - 0.15, len(db))
    if db[i] < lim:
        return _recuar_ate_o_som(db, lim, i), False
    ult = _ultimo_som_adiante(db, lim, i)
    teto = max(ws[-1]["e"] if ws else 0, t["fim"]) + 0.40
    if (ult + 1) / 100 > teto and t["fala_fim"] is None:
        return int(round(t["fim"] * 100)) - 1, True
    return ult, False


def fim_da_fala(db, lim, t, ws):
    n = len(db)
    ult, colada = _ultimo_som(db, lim, t, ws)
    k = ult + 1
    while k < n and db[k] < lim:
        k += 1
    som_depois = k / 100 if k < n else n / 100 + 4.0
    return (ult + 1) / 100, som_depois, colada


def _primeiro_som(db, lim, t, ws):
    ref = max(ws[0]["s"], t["inicio"]) if ws else t["inicio"]
    i = _indice(ref + 0.10, len(db))
    pri = _avancar_ate_o_som(db, lim, i) if db[i] < lim else _primeiro_som_atras(db, lim, i)
    if pri / 100 < min(ws[0]["s"] if ws else 1e9, t["inicio"]) - 0.40:
        pri = int(round(t["inicio"] * 100))
    return pri


def inicio_da_fala(db, lim, t, ws):
    pri = _primeiro_som(db, lim, t, ws)
    k = pri - 1
    while k > 0 and db[k] < lim:
        k -= 1
    return pri / 100, (k + 1) / 100 if k > 0 else -4.0


def medir_trecho(db, lim, t, ws):
    fim_som, som_depois, colada = fim_da_fala(db, lim, t, ws)
    ini_som, som_antes = inicio_da_fala(db, lim, t, ws)
    return {"ini_som": ini_som, "fim_som": fim_som, "som_antes": som_antes, "som_depois": som_depois, "colada": colada}
