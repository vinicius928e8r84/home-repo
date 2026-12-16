from statistics import median

from scripts.video.fala import PAUSA_MINIMA_S, normalizar

JANELA = 2
EIXOS = ("tom_hz", "energia_db", "duracao_s")


def lado(palavras, i, passo):
    achadas, j = [], i
    while len(achadas) < JANELA and 0 <= j + passo < len(palavras):
        antes, depois = sorted((palavras[j], palavras[j + passo]), key=lambda p: p["inicio"])
        if depois["inicio"] - antes["fim"] >= PAUSA_MINIMA_S:
            break
        j += passo
        achadas.append(palavras[j])
    return achadas


def vizinhas(palavras, i):
    return lado(palavras, i, -1) + lado(palavras, i, 1)


def saiu_forte(palavra, vizinhos):
    for eixo in EIXOS:
        valores = [v[eixo] for v in vizinhos if v.get(eixo) is not None]
        if palavra.get(eixo) is None or not valores:
            return None
        if palavra[eixo] <= median(valores):
            return False
    return True


def avaliar(grupos, fortes):
    alvo = {normalizar(f) for f in fortes}
    veredictos = []
    for palavras in grupos:
        for i, p in enumerate(palavras):
            if normalizar(p["palavra"]) in alvo:
                veredictos.append((p, saiu_forte(p, vizinhas(palavras, i))))
    return veredictos


def enfase_pct(grupos, fortes):
    avaliadas = [v for _, v in avaliar(grupos, fortes) if v is not None]
    if not avaliadas:
        return None
    return round(100 * sum(avaliadas) / len(avaliadas))
