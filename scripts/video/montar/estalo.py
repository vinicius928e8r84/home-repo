import numpy as np

BLOB_CURTO, BLOB_MAX, VALE_CURTO, VALE_LONGO, BUSCA, ABAIXO_DA_FALA, ABAIXO_DO_PICO = 7, 20, 3, 15, 60, 15.0, 12.0
PALAVRA_CURTA, BEIRA = 0.5, 0.05


def _dentro_da_palavra(w, inicio):
    return w["e"] - w["s"] <= PALAVRA_CURTA and w["s"] - BEIRA <= inicio


def forte_do(db, lim, janela):
    a, b = janela
    x = np.asarray(db[max(0, int(a * 100)):int(b * 100)])
    fala = x[x >= lim]
    return float(np.median(fala)) - ABAIXO_DA_FALA if len(fala) else None


def _firme(db, k, forte):
    return int((db[k:k + 10] >= forte).sum()) >= 7


def vale(db, onset, forte, palavra=None):
    db = np.asarray(db)
    n, i = len(db), int(round(onset * 100))
    if forte is None or i >= n:
        return None
    p = next((k for k in range(i, min(n, i + 15)) if db[k] >= forte), None)
    if p is None:
        return None
    q = p
    while q < n and db[q] >= forte:
        q += 1
    if q - p > BLOB_MAX:
        return None
    pico, fim = float(db[p:q].max()), min(n, q + BUSCA)
    r = next((k for k in range(q, fim) if db[k] >= forte and _firme(db, k, forte)), None)
    if r is None:
        return None
    precisa = VALE_CURTO if q - p <= BLOB_CURTO else VALE_LONGO
    if int((db[q:r] <= pico - ABAIXO_DO_PICO).sum()) < precisa:
        return None
    if palavra is not None and (palavra["e"] <= r / 100 or _dentro_da_palavra(palavra, p / 100)):
        return None
    return (q + int(np.argmin(db[q:r]))) / 100, r / 100
