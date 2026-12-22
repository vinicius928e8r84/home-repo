import numpy as np

from scripts.video.montar import corte_pausa, recorte_interno, rosto
from scripts.video.montar.base import dizer, mmss
from scripts.video.montar.tempo import inicio_das_cenas, palavras_em
from scripts.video.montar.texto import fim_de_frase


def quietos(db, lim, janela, minimo):
    a, b = janela
    i0, i1 = max(0, int(round(a * 100))), min(len(db), int(round(b * 100)))
    q, out, k = db[i0:i1] < lim, [], 0
    while k < len(q):
        if not q[k]:
            k += 1
            continue
        j = k
        while j < len(q) and q[j]:
            j += 1
        if (j - k) / 100 >= minimo:
            out.append(((i0 + k) / 100, (i0 + j) / 100))
        k = j
    return out


def emenda_solta(P, t):
    m = P.medida(t)
    return t["emenda"] == "," and not t["fixa"] and not m["colada"] and t["fim"] >= m["fim_som"] - 0.02


def _comeco(P, k, t):
    m = P.medida(t)
    ant = P.trechos[k - 1] if k else None
    apos = bool(ant) and ant["emenda"] == ","
    if apos and not emenda_solta(P, ant):
        return t["inicio"], None, None
    antes = max(t["antes"], P.pd.ritmo.emenda_antes) if apos else t["antes"]
    livre = min(m["som_antes"] + 0.02, m["ini_som"])
    if m["ini_fixo"]:
        livre = max(livre, min(t["inicio"], m["ini_som"]))
    a = max(m["ini_som"] - antes, livre)
    if m["ini_som"] - a < antes - 0.005:
        return max(0.0, m["ini_som"] - antes), antes, a
    return a, m["ini_som"] - a, None


def _extra_do_fim(P, k, t):
    extra = t.get("fim_extra")
    if extra is None:
        rt = P.pd.ritmo
        extra = rt.fim_do_video if k == len(P.trechos) - 1 else rt.fim_de_cena if t["emenda"] == "#" else 0.0
    return extra


def piso_da_folga(P, t):
    rt = P.pd.ritmo
    return rt.folga if t.get("folga") is None else rt.folga_minima


def _quadro_a_menos(P, k, t, fim):
    if t.get("folga") is None:
        return None
    rt, fps = P.pd.ritmo, P.pd.quadro.fps
    alvo = rt.folga if t.get("folga") is None else float(t["folga"])
    fu = (fim["f0"] + fim["n"]) / fps - P.medida(t)["fim_som"]
    if _extra_do_fim(P, k, t) == 0 and fim["n"] > 1 and fu > alvo + 0.005 and fu - 1 / fps >= rt.folga_minima - 0.005:
        return fu, fu - 1 / fps
    return None


def _fim(P, k, t):
    m, rt = P.medida(t), P.pd.ritmo
    if (t["emenda"] == "," and not emenda_solta(P, t)) or t["fixa"] or m["colada"]:
        return t["fim"], True, None
    b = m["fim_som"] + (rt.folga if t.get("folga") is None else float(t["folga"])) + _extra_do_fim(P, k, t)
    if m["som_depois"] - 0.02 < b + 1.0 / P.pd.quadro.fps:
        return b, False, max(m["som_depois"] - 0.02, m["fim_som"] + 0.02)
    return b, False, None


def _cortes_internos(P, t, m, janela):
    a, b = janela
    f, ws, rt = P.fontes[t["fonte"]], P.palavras_do(t), P.pd.ritmo
    salto = rosto.salto_de(P, f)
    cortes = []
    for qa, qb, estalo_ in corte_pausa.silencios_e_estalos(f, (a + 0.05, min(m["fim_som"], b)), rt):
        antes = [w for w in ws if w["s"] < qa + 0.05]
        pergunta = bool(antes) and antes[-1]["w"].rstrip("\"')]").endswith("?")
        medidas = (rt.folga_pergunta, rt.pre_pergunta) if pergunta else (rt.frase_depois, rt.frase_antes)
        frase = bool(antes) and fim_de_frase(antes[-1]["w"])
        tipo, medidas = ("f", medidas) if frase else ("h", (rt.hesitacao_depois, rt.hesitacao_antes))
        feito = corte_pausa.corte_da_pausa((qa, qb, estalo_), (rt, salto, medidas), f.db)
        if feito is not None:
            cortes.append((feito[0], feito[1], corte_pausa.tipo_do_corte(tipo, feito[2], rt)))
    return cortes


def _marcar_bordas(segs, n_pecas, bordas, m):
    (a, pre_real, tom_antes), (b, b_fixo, tom), fps, cauda = bordas
    ini, fim = segs[-n_pecas], segs[-1]
    ini["pre"] = pre_real
    if tom_antes is not None:
        ini["tom_antes"], ini["gravado_antes"] = tom_antes, m["ini_som"] - tom_antes
    if a > ini["f0"] / fps + 0.0005:
        ini["a"] = a
    fim_do_quadro = (fim["f0"] + fim["n"]) / fps
    if b_fixo and b < fim_do_quadro - 0.0005:
        fim["b"] = max(b, fim["f0"] / fps + 0.03)
    if tom is not None and tom < fim_do_quadro - 0.004:
        fim["tom"] = max(tom, fim["f0"] / fps + 0.03)
        fim["gravado"] = m["som_depois"] - m["fim_som"]
        if cauda is not None:
            fim["cauda"] = float(cauda)


def _pecas_do_trecho(P, k, t):
    m, fps = P.medida(t), P.pd.quadro.fps
    (a, pre_real, tom_antes), (b, b_fixo, tom) = _comeco(P, k, t), _fim(P, k, t)
    ini, lista = a, []
    meus = recorte_interno.cortes(P, t, (a, b), quietos)
    for ca, cb, tipo, c in recorte_interno.juntar(_cortes_internos(P, t, m, (a, b)), meus):
        lista.append([ini, ca, tipo, c])
        ini = cb
    lista.append([ini, b, t["emenda"], None])
    segs, f1 = [], 0
    for j, (s, e, tipo, _) in enumerate(lista):
        f0 = max(int(s * fps + 1e-6), f1 if j else 0)
        f1 = max(int(np.ceil(e * fps - 1e-6)), f0 + 1)
        segs.append({"k": k, "j": j, "cena": t["cena"], "fonte": t["fonte"], "f0": f0, "n": f1 - f0, "tela": t["tela"], "fim": tipo, "rosto": t.get("rosto")})
    menos = None if b_fixo or tom is not None else _quadro_a_menos(P, k, t, segs[-1])
    if menos:
        segs[-1]["n"] -= 1
        segs[-1]["fim_ajuste"] = menos
    _marcar_bordas(segs, len(lista), ((a, pre_real, tom_antes), (b, b_fixo, tom), fps, t.get("cauda")), m)
    recorte_interno.marcar(segs, [(j, l[3]) for j, l in enumerate(lista) if l[3]], fps, P.pd.som.tom_de_sala.transicao)
    corte_pausa.marcar(segs, [j for j, l in enumerate(lista) if not l[3] and l[2][:1] in ("h", "f") and len(l[2]) <= 2 and j < len(lista) - 1])
    return segs


ROSTO = 1.3


def _troca_o_zoom(segs, i, tempos, rt):
    desde, resto = tempos
    s = segs[i]
    if i and s["j"] == 0:
        return True
    if i and segs[i - 1]["fim"].endswith("!"):
        return True
    return bool(i and segs[i - 1]["fim"] == "f" and desde >= rt.min_plano and resto[(s["k"], s["j"])] >= rt.min_resto)


def _zoom_e_tempo(P, segs):
    fps, rt = P.pd.quadro.fps, P.pd.ritmo
    resto = {}
    for s in reversed(segs):
        resto[(s["k"], s["j"])] = s["n"] / fps + resto.get((s["k"], s["j"] + 1), 0.0)
    z, desde, t0 = 0, 0.0, 0.0
    for i, s in enumerate(segs):
        if _troca_o_zoom(segs, i, (desde, resto), rt):
            z, desde = z ^ 1, 0.0
        tela = P.telas[s["tela"]]
        s["zoom"], s["t"] = tela.get("rosto", ROSTO) if s.get("rosto") else tela.get("zooms", P.pd.zoom.niveis)[z], t0
        desde += s["n"] / fps
        t0 += s["n"] / fps
    return t0


def _descrever(P, segs, total):
    from scripts.video.montar.velocidade import saida, uniforme
    rt = P.pd.ritmo
    vel = uniforme(P)
    a_quanto = f"a {vel}x" if vel is not None else "com a velocidade de cada trecho"
    dizer(f"{len(P.trechos)} trechos, {len(P.fontes)} originais, {len(segs)} pecas; {mmss(total)} antes de acelerar, {mmss(saida(P, total))} {a_quanto}")
    hes, fr = sum(s["fim"][:1] == "h" for s in segs), sum(s["fim"][:1] == "f" for s in segs)
    dizer(f"pausas encurtadas dentro das tomadas: {hes} hesitacoes para {rt.hesitacao_depois + rt.hesitacao_antes:.2f} s e {fr} fins de frase para {rt.frase_depois + rt.frase_antes:.2f} s")
    for t in P.trechos:
        for linha in recorte_interno.descrever(P, t, recorte_interno.cortes(P, t, (t["inicio"], t["fim"]), quietos)):
            dizer(linha)
    ini = inicio_das_cenas(segs)
    cs = sorted(ini)
    for c, d in zip(cs, cs[1:] + [None]):
        fim = ini[d] if d else total
        n = sum(1 for t in P.trechos if t["cena"] == c)
        dizer(f"  cena {c:2d} {P.cenas[c]['nome']:28s} {mmss(saida(P, ini[c]))}  dura {mmss(saida(P, fim) - saida(P, ini[c]))}  {n} tomadas")


def plano(P, falar=False):
    if getattr(P, "_plano", None):
        return P._plano
    from scripts.video.montar.cobertura import cobrir
    from scripts.video.montar.motion_plano import animar
    segs = []
    for k, t in enumerate(P.trechos):
        segs += _pecas_do_trecho(P, k, t)
    total = _zoom_e_tempo(P, segs)
    cobrir(P, segs)
    P._plano = (segs, total)
    try:
        animar(P, segs)
    except Exception:
        P._plano = None
        raise
    if falar:
        _descrever(P, segs, total)
    return P._plano


def palavras_no_corte(P):
    return palavras_em(P, plano(P)[0])
