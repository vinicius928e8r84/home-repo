from scripts.video.montar.base import ErroDeMontagem, mmss

SILENCIO_MINIMO = 0.02
RAIO = 0.05
MARGEM = 1.0
BORDA = 0.04
COLADO = "colado"


def ler(i, t):
    brutos = t.get("cortar") or []
    if not isinstance(brutos, list) or any(not isinstance(c, (list, tuple)) or len(c) not in (2, 3) or (len(c) == 3 and c[2] != COLADO) for c in brutos):
        raise ErroDeMontagem(f"trecho {i + 1}: cortar deve ser uma lista de pares [de, ate], em segundos do original, ou [de, ate, \"colado\"] para emendar no meio do som")
    cortes = [(float(c[0]), float(c[1])) for c in brutos]
    for k, (a, b) in enumerate(cortes):
        if not t["inicio"] < a < b < t["fim"]:
            raise ErroDeMontagem(f"trecho {i + 1}: o recorte {a}-{b} precisa ficar por dentro do trecho ({t['inicio']}-{t['fim']}); na ponta, mude inicio ou fim")
        if k and a <= cortes[k - 1][1]:
            raise ErroDeMontagem(f"trecho {i + 1}: os recortes {cortes[k - 1][0]}-{cortes[k - 1][1]} e {a}-{b} se tocam ou estao fora de ordem")
    return cortes


def colados(t):
    return [(float(c[0]), float(c[1])) for c in t.get("cortar") or () if len(c) == 3]


def _distancia(vao, ponto):
    return max(vao[0] - ponto, ponto - vao[1], 0.0)


def _vao_perto(f, quietos, ponto, ritmo):
    raio = getattr(ritmo, "recorte_raio", RAIO)
    minimo = getattr(ritmo, "recorte_silencio", SILENCIO_MINIMO)
    vaos = [v for v in quietos(f.db, f.limiar, (ponto - raio - MARGEM, ponto + raio + MARGEM), minimo) if _distancia(v, ponto) <= raio]
    return min(vaos, key=lambda v: (_distancia(v, ponto), abs((v[0] + v[1]) / 2 - ponto))) if vaos else None


def _vao_da_palavra(f, ponto, lado):
    ws = f.palavras
    if any(w["s"] < ponto - RAIO and ponto + RAIO < w["e"] for w in ws):
        return None
    if lado == "comeca":
        bordas = [w["e"] for w in ws if w["e"] <= ponto + RAIO]
        return (max(bordas), max(bordas) + BORDA) if bordas else None
    bordas = [w["s"] for w in ws if w["s"] >= ponto - RAIO]
    return (min(bordas) - BORDA, min(bordas)) if bordas else None


def _vaos(P, f, quietos, onde):
    i, corte = onde
    saida = []
    for ponto, lado in zip(corte, ("comeca", "termina")):
        vao = _vao_perto(f, quietos, ponto, P.pd.ritmo) or _vao_da_palavra(f, ponto, lado)
        if vao is None:
            raise ErroDeMontagem(f"trecho {i + 1}: o recorte {lado} em {mmss(ponto)} do original, que nao e pausa nem borda de palavra (ate {RAIO:.2f} s); "
                                 "o corte cairia no meio de uma palavra. Conserto: ponha o ponto no fim ou no comeco de uma palavra do palavras.json")
        saida.append(vao)
    if saida[0][1] > saida[1][0] + 1e-9 and saida[0][0] >= saida[1][0] - 1e-9:
        raise ErroDeMontagem(f"trecho {i + 1}: o recorte {mmss(corte[0])}-{mmss(corte[1])} nao tem fala por dentro: os dois pontos caem na mesma pausa")
    return saida


def _cauda(P, antes):
    folga, fps = P.pd.ritmo.folga, P.pd.quadro.fps
    qa, qb = antes
    fim, livre = qa + folga, qb - SILENCIO_MINIMO
    tom = max(livre, qa + SILENCIO_MINIMO) if livre < fim + 1.0 / fps else None
    return fim, tom, qb - qa


def _cabeca(P, depois):
    pre, fps = P.pd.ritmo.pre, P.pd.quadro.fps
    qa, qb = depois
    inicio, livre = qb - pre, qa + SILENCIO_MINIMO
    tom = livre if int(inicio * fps) / fps < livre - 0.002 else None
    return inicio, tom, qb - qa


def _colado(corte):
    a, b = corte
    return {"corte": corte, "ca": a, "cb": b, "tom": None, "gravado": 0.0, "tom_ini": None, "gravado_ini": 0.0, "de": a, "ate": b}


def _um(P, f, quietos, onde):
    corte = onde[1]
    antes, depois = _vaos(P, f, quietos, onde)
    fim, tom, gravado = _cauda(P, antes)
    inicio, tom_ini, gravado_ini = _cabeca(P, depois)
    return {"corte": corte, "ca": fim, "cb": inicio, "tom": tom, "gravado": gravado, "tom_ini": tom_ini, "gravado_ini": gravado_ini, "de": antes[0], "ate": depois[1]}


def cortes(P, t, janela, quietos):
    f = P.fontes[t["fonte"]]
    colar = t.get("colados") or ()
    saida = [_colado(c) if c in colar else _um(P, f, quietos, (t["i"], c)) for c in t.get("cortar") or ()]
    for c in saida:
        if c["ca"] <= janela[0] or c["cb"] >= janela[1]:
            raise ErroDeMontagem(f"trecho {t['i'] + 1}: o recorte {mmss(c['corte'][0])}-{mmss(c['corte'][1])} cai fora do trecho depois de achar a pausa; mude inicio ou fim")
    return saida


def sem_as_cortadas(ws, cortes):
    return [w for w in ws if not any(a <= (w["s"] + w["e"]) / 2 <= b for a, b in cortes)]


def juntar(automaticos, meus):
    tomados = [(c["de"] - 0.01, c["ate"] + 0.01) for c in meus]
    livres = [(ca, cb, tipo, None) for ca, cb, tipo in automaticos if not any(ca < z and a < cb for a, z in tomados)]
    return sorted(livres + [(c["ca"], c["cb"], "r", c) for c in meus], key=lambda c: c[0])


def marcar(segs, indices, fps, transicao):
    for j, c in indices:
        antes, depois = segs[j], segs[j + 1]
        if c["tom"] is not None:
            antes["tom"] = max(c["tom"], antes["f0"] / fps + 0.03)
            antes["gravado"] = c["gravado"]
        if c["tom_ini"] is not None:
            depois["tom_antes"] = max(c["tom_ini"], depois["f0"] / fps) + transicao


def descrever(P, t, meus):
    f = P.fontes[t["fonte"]]
    saida = []
    for c in meus:
        ws = [w["w"] for w in f.palavras if c["corte"][0] <= (w["s"] + w["e"]) / 2 <= c["corte"][1]]
        cauda = f"cauda: {c['gravado']:.2f} s de silencio gravado" + (" e o resto da folga em tom de sala" if c["tom"] is not None else "")
        cabeca = f"cabeca: {c['gravado_ini']:.2f} s de silencio gravado" + (" e o resto da folga em tom de sala" if c["tom_ini"] is not None else "")
        if c["ca"] == c["corte"][0] and c["cb"] == c["corte"][1] and c["corte"] in (t.get("colados") or ()):
            cauda, cabeca = "emenda colada no meio do som, sem folga", "so a rampa da emenda"
        saida.append(f"trecho {t['i'] + 1} (cena {t['cena']}): sai “{' '.join(ws)}” ({mmss(c['corte'][0])} a {mmss(c['corte'][1])} do original) por dentro do take; {cauda}; {cabeca}")
    return saida
