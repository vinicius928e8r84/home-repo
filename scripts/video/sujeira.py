import re
from difflib import SequenceMatcher

PARECIDA = 0.8
PARECIDA_DA_JUNTA = 0.9
MINIMO_PARA_PARECER = 4
MAIOR_REPETICAO = 3
SINONIMOS = {"ok": "okay"}
DURAS = ("falso começo", "palavra repetida", "fora do texto", "faltando")
MOLE = "trocada"


def forma(palavra):
    f = re.sub(r"[^a-z0-9]", "", palavra.lower())
    return SINONIMOS.get(f, f)


def palavras_do_texto(texto):
    return [f for f in (forma(p) for p in re.split(r"\s+", texto or "")) if f]


def do_ouvido(palavras):
    return [{"s": p["inicio"], "e": p["fim"], "w": p["palavra"]} for p in palavras]


def semelhante(a, b, minimo=PARECIDA):
    return min(len(a), len(b)) >= MINIMO_PARA_PARECER and SequenceMatcher(None, a, b).ratio() >= minimo


def parecida_com(f, vocabulario, minimo=PARECIDA):
    return f if f in vocabulario else next((v for v in sorted(vocabulario) if semelhante(f, v, minimo)), None)


def casar_com_o_texto(formas, vocabulario):
    return [parecida_com(f, vocabulario) or f for f in formas]


def sem_os_cortes(ws, cortes):
    return [w for w in ws if not any(a <= (w["s"] + w["e"]) / 2 < b for a, b in cortes)]


def juntar_ouvidas(ws, formas, vocabulario):
    saida_w, saida_f, i = [], [], 0
    while i < len(ws):
        junta = formas[i] + formas[i + 1] if i + 1 < len(ws) else None
        achada = parecida_com(junta, vocabulario, PARECIDA_DA_JUNTA) if junta else None
        if achada and not (formas[i] in vocabulario and formas[i + 1] in vocabulario):
            saida_w.append({"s": ws[i]["s"], "e": ws[i + 1]["e"], "w": f"{ws[i]['w']} {ws[i + 1]['w']}"})
            saida_f.append(achada)
            i += 2
            continue
        saida_w.append(ws[i])
        saida_f.append(formas[i])
        i += 1
    return saida_w, saida_f


def juntar_do_texto(alvo, ouvidas):
    ficam, saida, i = set(ouvidas), [], 0
    while i < len(alvo):
        junta = alvo[i] + alvo[i + 1] if i + 1 < len(alvo) else None
        achada = parecida_com(junta, ficam, PARECIDA_DA_JUNTA) if junta else None
        if achada and not (alvo[i] in ficam and alvo[i + 1] in ficam):
            saida.append(achada)
            i += 2
            continue
        saida.append(alvo[i])
        i += 1
    return saida


def tem_dobro(texto, bloco):
    n = len(bloco)
    return any(texto[i:i + 2 * n] == bloco + bloco for i in range(len(texto) - 2 * n + 1))


def repetidas(formas, texto):
    marcadas, i = set(), 0
    while i < len(formas):
        for n in range(MAIOR_REPETICAO, 0, -1):
            bloco = formas[i:i + n]
            if len(bloco) == n and formas[i + n:i + 2 * n] == bloco and not tem_dobro(texto, bloco):
                marcadas.update(range(i, i + n))
                i += n - 1
                break
        i += 1
    return marcadas


def alinhar(formas, texto, ficam):
    extras, trocadas, faltam = set(), set(), []
    ouvidas = [formas[i] for i in ficam]
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, ouvidas, texto, autojunk=False).get_opcodes():
        if tag == "replace" and i2 - i1 == j2 - j1:
            trocadas.update(ficam[i1:i2])
        elif tag in ("delete", "replace"):
            extras.update(ficam[i1:i2])
        if tag in ("insert", "replace") and not (tag == "replace" and i2 - i1 == j2 - j1) and 0 < i1 and j2 < len(texto):
            faltam.append((ficam[i1 - 1] + 1, texto[j1:j2]))
    return extras, trocadas, faltam


def tipo_do_bloco(indices, so_repetidas, so_extras):
    if indices <= so_repetidas:
        return "palavra repetida"
    return "fora do texto" if indices <= so_extras else "falso começo"


def blocos(marcadas):
    saida, atual = [], []
    for i in sorted(marcadas):
        if atual and i != atual[-1] + 1:
            saida.append(atual)
            atual = []
        atual.append(i)
    return saida + ([atual] if atual else [])


def achado(ws, indices, tipo):
    palavras = [ws[i]["w"] for i in indices]
    return {"tipo": tipo, "s": ws[indices[0]]["s"], "e": ws[indices[-1]]["e"], "palavras": palavras, "texto": " ".join(palavras)}


def faltantes(ws, faltam):
    saida = []
    for posicao, falta in faltam:
        ponto = ws[posicao - 1]["e"]
        saida.append({"tipo": "faltando", "s": ponto, "e": ponto, "palavras": list(falta), "texto": " ".join(falta)})
    return saida


def achar(ws, texto, cortes=()):
    ws = [w for w in sem_os_cortes(ws, cortes) if forma(w["w"])]
    alvo = palavras_do_texto(texto)
    if not ws or not alvo:
        return []
    ws, formas = juntar_ouvidas(ws, [forma(w["w"]) for w in ws], set(alvo))
    alvo = juntar_do_texto(alvo, set(formas))
    formas = casar_com_o_texto(formas, set(alvo))
    rep = repetidas(formas, alvo)
    extras, trocadas, faltam = alinhar(formas, alvo, [i for i in range(len(formas)) if i not in rep])
    achados = [achado(ws, b, tipo_do_bloco(set(b), rep, extras)) for b in blocos(rep | extras)]
    achados += [achado(ws, [i], MOLE) for i in sorted(trocadas)]
    return sorted(achados + faltantes(ws, faltam), key=lambda a: (a["s"], a["e"]))


def duros(achados):
    return [a for a in achados if a["tipo"] in DURAS]
