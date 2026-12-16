import math
from statistics import median

from scripts.video import acustica
from scripts.video.prototipo_treino import config


def vozeados(curvas, inicio, fim):
    return [v for v in acustica.dentro(curvas["tom_t"], curvas["tom_hz"], inicio, fim) if v > 0]


def sem_trechos_curtos(tom_hz):
    limpo, inicio = list(tom_hz), None
    for i, valor in enumerate([*tom_hz, 0]):
        if valor > 0 and inicio is None:
            inicio = i
        elif valor <= 0 and inicio is not None:
            if i - inicio < config.TRECHO_VOZEADO_MINIMO_QUADROS:
                limpo[inicio:i] = [0] * (i - inicio)
            inicio = None
    return limpo


def para_desenho(curvas):
    return {**curvas, "tom_hz": sem_trechos_curtos(curvas["tom_hz"])}


def alisado(tom_hz):
    raio = config.RAIO_DO_ALISAMENTO
    liso = []
    for i, valor in enumerate(tom_hz):
        vizinhos = [v for v in tom_hz[max(0, i - raio):i + raio + 1] if v > 0]
        liso.append(float(median(vizinhos)) if valor > 0 else 0.0)
    return liso


def mediana_do_falante(curvas, inicio, fim):
    tons = vozeados(curvas, inicio, fim)
    return float(median(tons)) if tons else None


def semitons(hz, base_hz):
    return round(12 * math.log2(hz / base_hz), 2)


def da_palavra(curvas, palavra, base_hz):
    if not base_hz:
        return [None] * config.PONTOS_DA_CURVA
    inicio, fim = palavra["inicio"], palavra["fim"]
    passo = (fim - inicio) / config.PONTOS_DA_CURVA
    pontos = []
    for i in range(config.PONTOS_DA_CURVA):
        tons = vozeados(curvas, inicio + i * passo, inicio + (i + 1) * passo)
        cheio = len(tons) >= config.QUADROS_MINIMOS_DO_PONTO
        pontos.append(semitons(float(median(tons)), base_hz) if cheio else None)
    return pontos


def anexar(curvas, palavras):
    if not palavras:
        return None
    limpas = para_desenho(curvas)
    base = mediana_do_falante(limpas, palavras[0]["inicio"], palavras[-1]["fim"])
    for palavra in palavras:
        palavra["curva"] = da_palavra(limpas, palavra, base)
        palavra["tom_st"] = semitons(palavra["tom_hz"], base) if base and palavra.get("tom_hz") else None
    return round(base, 1) if base else None


def correlacao(pares):
    n = len(pares)
    if n < 3:
        return None
    media_a, media_b = sum(a for a, _ in pares) / n, sum(b for _, b in pares) / n
    soma = sum((a - media_a) * (b - media_b) for a, b in pares)
    desvio_a = math.sqrt(sum((a - media_a) ** 2 for a, _ in pares))
    desvio_b = math.sqrt(sum((b - media_b) ** 2 for _, b in pares))
    if not desvio_a or not desvio_b:
        return None
    return round(soma / (desvio_a * desvio_b), 2)


def semelhanca(modelo, dito):
    pares = [(m, d) for m, d in zip(modelo, dito) if m is not None and d is not None]
    r = correlacao(pares)
    return None if r is None else {"r": r, "n": len(pares)}


def contorno(curvas, base_hz=None, inicio=None, fim=None):
    liso = alisado(sem_trechos_curtos(curvas["tom_hz"]))
    pares = [(float(t), hz) for t, hz in zip(curvas["tom_t"], liso) if hz > 0]
    if inicio is not None:
        pares = [(t, hz) for t, hz in pares if inicio <= t <= fim]
    if not pares:
        return {"base_hz": None, "inicio": None, "fim": None, "pontos": []}
    base = base_hz or float(median(hz for _, hz in pares))
    salto = max(1, -(-len(pares) // config.PONTOS_DO_CONTORNO))
    pontos = [[round(t, 3), semitons(hz, base)] for t, hz in pares[::salto]]
    return {"base_hz": round(base, 1), "inicio": round(pares[0][0], 3), "fim": round(pares[-1][0], 3), "pontos": pontos}
