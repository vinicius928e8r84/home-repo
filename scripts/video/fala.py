import re
import statistics

FOLGA_DA_FALA_S = 1.0
JANELA_DO_RECOMECO = 10
PAUSA_MINIMA_S = 0.5
SILENCIO_LONGO_S = 30.0
CERTEZA_MINIMA = 0.5
NUMEROS_DA_TOMADA = {"one", "two", "three", "four", "five", "1", "2", "3", "4", "5"}
NUMEROS_POR_EXTENSO = {
    "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight",
    "9": "nine", "10": "ten", "11": "eleven", "12": "twelve", "13": "thirteen", "15": "fifteen", "16": "sixteen",
    "20": "twenty", "29": "twenty-nine", "30": "thirty", "58": "fifty-eight", "60": "sixty", "66": "sixty-six",
    "69": "sixty-nine", "72": "seventy-two",
}
FUNCIONAIS = set(
    "a an the of in on at to and or but so is are was were it its this that i you we my me be been do did not "
    "have has with for as by from there here".split()
)


def normalizar(texto):
    limpo = re.sub(r"[^\w'-]", "", texto.lower().replace("’", "'"))
    return NUMEROS_POR_EXTENSO.get(limpo, limpo)


def e_anuncio_de_tomada(formas, i):
    atual = formas[i]
    depois = i + 1 < len(formas) and formas[i + 1] in NUMEROS_DA_TOMADA
    antes = i > 0 and formas[i - 1] == "take" and atual in NUMEROS_DA_TOMADA
    return (atual == "take" and depois) or antes


def sem_anuncio_de_tomada(palavras):
    formas = [normalizar(p["palavra"]) for p in palavras]
    return [p for i, p in enumerate(palavras) if not e_anuncio_de_tomada(formas, i)]


def tempo_de_fala(palavras, folga=FOLGA_DA_FALA_S):
    total, inicio, fim = 0.0, None, None
    for p in palavras:
        if inicio is None:
            inicio, fim = p["inicio"], p["fim"]
        elif p["inicio"] - fim <= folga:
            fim = p["fim"]
        else:
            total += fim - inicio
            inicio, fim = p["inicio"], p["fim"]
    return total + (fim - inicio if inicio is not None else 0.0)


def pedacos(palavras, folga=FOLGA_DA_FALA_S):
    achados, atual = [], []
    for p in palavras:
        if atual and p["inicio"] - atual[-1]["fim"] > folga:
            achados.append(atual)
            atual = []
        atual.append(p)
    return achados + ([atual] if atual else [])


def repeticao_do_bigrama(formas, i):
    par = (formas[i], formas[i + 1])
    so_funcionais = par[0] in FUNCIONAIS and par[1] in FUNCIONAIS
    for j in range(i + 2, min(i + 2 + JANELA_DO_RECOMECO, len(formas) - 1)):
        if (formas[j], formas[j + 1]) == par and (not so_funcionais or j == i + 2):
            return j
    return None


def recomecos(palavras):
    formas = [normalizar(p["palavra"]) for p in palavras]
    achados = [(i, repeticao_do_bigrama(formas, i)) for i in range(len(formas) - 1)]
    corridas, ultima = [], None
    for i, j in (a for a in achados if a[1] is not None):
        if ultima is not None and j - ultima[1] <= 1 and i - ultima[0] <= 1:
            ultima = (i, j)
            continue
        corridas.append((i, j))
        ultima = (i, j)
    return [(round(palavras[j]["inicio"], 2), " ".join(formas[j:j + 2])) for _, j in corridas]


def pausas_entre_palavras(palavras):
    return [b["inicio"] - a["fim"] for a, b in zip(palavras, palavras[1:])]


def contar_pausas(grupos):
    pausas = [p for g in grupos for p in pausas_entre_palavras(g)]
    return {
        "pausas_05": sum(1 for p in pausas if p >= PAUSA_MINIMA_S),
        "silencios_30": sum(1 for p in pausas if p > SILENCIO_LONGO_S),
    }


def trechos_limpos(grupos):
    todos = [c for g in grupos for c in pedacos(g)]
    return [c for c in todos if not recomecos(c)]


def clareza_pct(palavras):
    certeza = [p["certeza"] for p in palavras if p.get("certeza") is not None]
    if not certeza:
        return None
    return round(100 * sum(1 for c in certeza if c < CERTEZA_MINIMA) / len(certeza), 1)


def medidas_de_fala(grupos):
    palavras = [p for g in grupos for p in g]
    fala_s = sum(tempo_de_fala(g) for g in grupos)
    achados = [r for g in grupos for r in recomecos(g)]
    limpos = [len(c) for c in trechos_limpos(grupos)]
    return {
        "palavras": len(palavras),
        "fala_s": round(fala_s, 1),
        "ppm": round(len(palavras) / (fala_s / 60)),
        "recomecos": round(len(achados) / (fala_s / 60), 1),
        "recomecos_n": len(achados),
        "limpo_max": max(limpos) if limpos else None,
        "limpo_mediana": statistics.median(limpos) if limpos else None,
        "clareza_pct": clareza_pct(palavras),
        **contar_pausas(grupos),
    }
