import numpy as np

from scripts.video.montar import estalo

BORDA_DO_ESTALO = 2


def _rms30(db, janela):
    p = np.power(10.0, np.pad(np.asarray(db, dtype=np.float64), 1, mode="edge") / 10)
    return 10 * np.log10(np.convolve(p, np.ones(round(janela * 100)) / round(janela * 100), mode="valid") + 1e-12)


def silencios(f, janela, rt):
    return [(qa, qb) for qa, qb, _ in silencios_e_estalos(f, janela, rt)]


def silencios_e_estalos(f, janela, rt):
    i0, i1 = max(0, int(round(janela[0] * 100))), min(len(f.db), int(round(janela[1] * 100)))
    db = np.asarray(f.db[i0:i1])
    fala = db[db >= f.limiar]
    if len(fala) == 0:
        return []
    quieto = _rms30(db, rt.janela_rms) < float(np.median(fala)) - rt.silencio_abaixo_da_fala
    saida, k = [], 0
    while k < len(quieto):
        if not quieto[k]:
            k += 1
            continue
        j = k
        while j < len(quieto) and quieto[j]:
            j += 1
        if (j - k) / 100 >= rt.pausa_longa:
            saida.append(((i0 + max(k - 1, 0)) / 100, (i0 + min(j + 1, len(quieto))) / 100))
        k = j
    forte = float(np.median(fala)) - estalo.ABAIXO_DA_FALA
    return [(qa, *_sem_estalo(f, qb, forte, janela[1])) for qa, qb in saida]


def _sem_estalo(f, qb, forte, ate):
    seguinte = next((w for w in getattr(f, "palavras", None) or () if w["e"] > qb), None)
    v = estalo.vale(f.db, qb, forte, seguinte)
    return (v[1], (qb, v[0])) if v and v[1] < ate else (qb, None)


def sem_o_estalo(db, estalo_):
    if estalo_ is None:
        return db
    limpo = np.array(db, dtype=np.float32)
    limpo[int(round(estalo_[0] * 100)) - BORDA_DO_ESTALO:int(round(estalo_[1] * 100)) + 1] = -120.0
    return limpo


def janela(quieto, rt, medidas):
    qa, qb = quieto
    depois, antes = medidas
    mexe = rt.folga_do_salto / 2
    ini, fim = qa + depois - mexe, qb - antes + mexe
    return None if fim - ini - rt.folga_do_salto < rt.corte_minimo else (ini, fim)


def _abaixo_do_teto(db, a, b, teto):
    i0, i1 = int(np.floor(a * 100 + 1e-6)), int(np.ceil(b * 100 - 1e-6)) + 1
    return b > a and len(db) >= i1 and float(np.max(db[i0:i1])) <= teto


def fim_do_estalo(db, estalo_, teto):
    if estalo_ is None:
        return None
    i0, i1 = int(round(estalo_[0] * 100)) - BORDA_DO_ESTALO, int(round(estalo_[1] * 100)) + 1
    altos = [k for k in range(max(i0, 0), min(i1, len(db))) if db[k] > teto]
    return (altos[-1] + 1) / 100 if altos else None


def escolher(jan, salto, rt, db):
    ini, fim, *resto = jan
    depois_de = resto[0] if resto else None
    larg = fim - ini - rt.folga_do_salto
    candidatos = [c for c in (ini + rt.folga_do_salto * k / 4 for k in range(5)) if depois_de is None or c + larg >= depois_de - 1e-6]
    livres = [c for c in candidatos if _abaixo_do_teto(db, c, c + larg, rt.corte_teto_db)]
    if not livres:
        return None
    if salto is None:
        return min(livres, key=lambda c: abs(c - (ini + rt.folga_do_salto / 2))), None
    a = min(livres, key=lambda c: salto(c, c + larg))
    return a, salto(a, a + larg)


def _tentar(quieto, como, db, depois_de):
    rt, salto, medidas = como
    qa, qb = quieto
    jan = janela(quieto, rt, medidas) if qb - qa > sum(medidas) + 0.03 else None
    escolha = escolher((*jan, depois_de), salto, rt, db) if jan is not None else None
    if escolha is None:
        return None
    ini, sal = escolha
    return ini, ini + jan[1] - jan[0] - rt.folga_do_salto, sal


def corte_da_pausa(pausa, como, db):
    qa, qb, estalo_ = pausa
    teto = como[0].corte_teto_db
    feito = _tentar((qa, qb), como, sem_o_estalo(db, estalo_), fim_do_estalo(db, estalo_, teto))
    if feito is None and estalo_ is not None:
        feito = _tentar((qa, estalo_[0]), como, db, None)
    return feito


def tipo_do_corte(tipo, salto, rt):
    return tipo + ("!" if salto is not None and salto > rt.salto_visivel else "")


def marcar(segs, indices):
    for j in indices:
        segs[j]["jl"] = "L" if segs[j]["fim"][0] == "f" else "J"
        segs[j]["cola_depois"] = segs[j + 1]["cola_antes"] = True


def _quieto(f, a, b):
    i0, i1 = int(a * 100), int(b * 100) + 1
    return bool(len(f.db) >= i1 and (f.db[i0:i1] < f.limiar).all())


def _fusao(fundo, entra, c):
    r = np.linspace(0.0, 1.0, c, dtype=np.float32)
    return fundo * (1 - r) + entra * r


def deslocar(P, segs, partes, mics):
    q, sm = P.pd.quadro, P.pd.som
    sr, spf = q.amostragem, q.amostragem // q.fps
    d, c = int(sm.jl_desloca * sr), int(sm.jl_fusao * sr)
    feitos = []
    for i, (a, b) in enumerate(zip(segs, segs[1:])):
        if "jl" not in a or a["fonte"] != b["fonte"] or a["k"] != b["k"]:
            continue
        mic, f = mics[a["fonte"]], P.fontes[a["fonte"]]
        fim_a, ini_b = (a["f0"] + a["n"]) * spf, b["f0"] * spf
        if a["jl"] == "L" and len(partes[i + 1]) > d > c and _quieto(f, fim_a / sr, (fim_a + d) / sr) and _quieto(f, b["f0"] / q.fps, b["f0"] / q.fps + d / sr):
            cont = np.array(mic[fim_a:fim_a + d], dtype=np.float32) / 32768
            cont[d - c:] = _fusao(cont[d - c:], partes[i + 1][d - c:d], c)
            partes[i + 1][:d] = cont
            feitos.append(i)
        elif a["jl"] == "J" and len(partes[i]) > d > c and _quieto(f, ini_b / sr - d / sr, ini_b / sr) and _quieto(f, fim_a / sr - d / sr, fim_a / sr):
            pre = np.array(mic[ini_b - d:ini_b], dtype=np.float32) / 32768
            partes[i][-d:-d + c] = _fusao(partes[i][-d:-d + c], pre[:c], c)
            partes[i][-d + c:] = pre[c:]
            feitos.append(i)
        else:
            r = np.linspace(0.0, 1.0, c, dtype=np.float32)
            partes[i][-c:] *= r[::-1]
            partes[i + 1][:c] *= r
    return feitos
