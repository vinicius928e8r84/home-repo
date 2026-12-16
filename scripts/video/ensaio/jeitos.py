import math
from itertools import combinations
from statistics import mean, median

from scripts.video import acustica
from scripts.video.ensaio import config, corte

MEDIDAS = ("duracao_pct", "energia_db", "tom_st")


def tom_mediano(wav):
    try:
        curvas = acustica.curvas(acustica.carregar_som(wav))
    except acustica.ErroAcustico:
        return None
    vozeado = [float(f) for f in curvas["tom_hz"] if f > 0]
    return median(vozeado) if vozeado else None


def medidas_do_audio(env, cortes, wav):
    pico = corte.pico_do_audio(env)
    fala = [d for d in env["db"] if d >= pico - config.LIMIARES["corte"]["silencio_db_abaixo_do_pico"]]
    return {
        "duracao_s": round(cortes[-1]["t"] - cortes[0]["t"], 2),
        "energia_db": round(mean(fala), 1) if fala else None,
        "tom_hz": tom_mediano(wav),
    }


def diferenca(a, b):
    achado = {}
    if a["duracao_s"] and b["duracao_s"]:
        achado["duracao_pct"] = round(100 * abs(a["duracao_s"] - b["duracao_s"]) / max(a["duracao_s"], b["duracao_s"]), 1)
    if a["energia_db"] is not None and b["energia_db"] is not None:
        achado["energia_db"] = round(abs(a["energia_db"] - b["energia_db"]), 1)
    if a["tom_hz"] and b["tom_hz"]:
        achado["tom_st"] = round(abs(12 * math.log2(a["tom_hz"] / b["tom_hz"])), 1)
    return achado


def distinto(diferencas):
    minimos = config.LIMIARES["diferenca_entre_jeitos"]
    passou = [m for m in MEDIDAS if diferencas.get(m) is not None and diferencas[m] >= minimos[m]]
    return len(passou) >= minimos["medidas_minimas"]


def comparar(por_jeito):
    pares = {}
    for um, outro in combinations(config.JEITOS, 2):
        medidas = [diferenca(t[um], t[outro]) for t in por_jeito if um in t and outro in t]
        mediana = {m: round(median(d[m] for d in medidas if m in d), 1) for m in MEDIDAS if any(m in d for d in medidas)}
        pares[f"{um}-{outro}"] = {**mediana, "distintos": distinto(mediana), "trechos": len(medidas)}
    return pares
