import numpy as np


def janela(ws, quieto, rt, medidas):
    qa, qb = quieto
    depois, antes = medidas
    ini, fim = qa + depois, qb - antes
    anteriores = [w for w in ws if w["s"] < qa + 0.05]
    seguintes = [w for w in ws if w["s"] >= qa + 0.05]
    if anteriores:
        ini = max(ini, anteriores[-1]["e"] + rt.margem_cauda)
    if seguintes:
        fim = min(fim, seguintes[0]["s"] - rt.margem_cabeca)
    toca = any(w["s"] - rt.margem_cabeca < fim and w["e"] + rt.margem_cauda > ini for w in ws)
    return None if toca or fim - ini < rt.corte_minimo else (ini, fim)


def escolher(jan, salto, rt):
    ini, fim = jan
    folga = min(rt.folga_do_salto, fim - ini - rt.corte_minimo)
    if salto is None:
        return ini, fim, None
    if folga <= 0:
        return ini, fim, salto(ini, fim)
    larg = fim - ini - folga
    candidatos = [ini + folga * k / 4 for k in range(5)]
    a = min(candidatos, key=lambda c: salto(c, c + larg))
    return a, a + larg, salto(a, a + larg)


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
