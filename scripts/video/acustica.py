from statistics import median

from scripts.video.limiares import LIMIARES

TOM_MINIMO_HZ = 75
TOM_MAXIMO_HZ = 350
PASSO_S = 0.01
QUADROS_MINIMOS_DAS_PONTAS = 6


class ErroAcustico(Exception):
    pass


def carregar_som(caminho_wav):
    try:
        import parselmouth
    except ImportError as erro:
        raise ErroAcustico(
            "falta a parselmouth: pip install -r scripts/video/requirements.txt (faster-whisper e praat-parselmouth)"
        ) from erro
    return parselmouth.Sound(caminho_wav)


def curvas(som):
    tom = som.to_pitch(time_step=PASSO_S, pitch_floor=TOM_MINIMO_HZ, pitch_ceiling=TOM_MAXIMO_HZ)
    energia = som.to_intensity(minimum_pitch=TOM_MINIMO_HZ, time_step=PASSO_S)
    return {
        "tom_t": tom.xs(), "tom_hz": tom.selected_array["frequency"],
        "energia_t": energia.xs(), "energia_db": energia.values[0],
    }


def dentro(tempos, valores, inicio, fim):
    return [v for t, v in zip(tempos, valores) if inicio <= t <= fim]


def pontas_do_tom(vozeados):
    if len(vozeados) < QUADROS_MINIMOS_DAS_PONTAS:
        return None, None
    terco = len(vozeados) // 3
    return round(float(median(vozeados[:terco])), 1), round(float(median(vozeados[-terco:])), 1)


def percentil(valores, fracao):
    ordenados = sorted(valores)
    return ordenados[int(fracao * (len(ordenados) - 1))]


def medir_palavra(c, inicio, fim):
    vozeados = [v for v in dentro(c["tom_t"], c["tom_hz"], inicio, fim) if v > 0]
    energias = dentro(c["energia_t"], c["energia_db"], inicio, fim)
    tom_ini, tom_fim = pontas_do_tom(vozeados)
    return {
        "tom_hz": round(float(median(vozeados)), 1) if vozeados else None,
        "tom_max_hz": round(float(percentil(vozeados, LIMIARES["forte"]["pico_de_altura_percentil"])), 1) if vozeados else None,
        "tom_ini_hz": tom_ini,
        "tom_fim_hz": tom_fim,
        "energia_db": round(float(sum(energias) / len(energias)), 1) if energias else None,
        "energia_max_db": round(float(max(energias)), 1) if energias else None,
        "duracao_s": round(fim - inicio, 3),
    }


def anexar(palavras, caminho_wav, deslocamento=0.0):
    c = curvas(carregar_som(caminho_wav))
    for p in palavras:
        p.update(medir_palavra(c, p["inicio"] - deslocamento, p["fim"] - deslocamento))
    return palavras
