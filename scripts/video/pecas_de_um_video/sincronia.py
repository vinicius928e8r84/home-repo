import re

from scripts.video.montar.base import FF, rodar

SILENCIO_DB = -35
SILENCIO_MINIMO_S = 0.35
FALA_NO_SILENCIO_MAXIMA = 0.12


def silencios(video, inicio, fim):
    r = rodar([*[x if x != "error" else "info" for x in FF], "-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}", "-i", str(video), "-vn",
               "-af", f"silencedetect=n={SILENCIO_DB}dB:d={SILENCIO_MINIMO_S}", "-f", "null", "-"], capture_output=True, text=True)
    pares = re.findall(r"silence_end: (-?[\d.]+) \| silence_duration: ([\d.]+)", r.stderr)
    return [(inicio + float(ate) - float(dura), inicio + float(ate)) for ate, dura in pares]


def fala_no_silencio(palavras, mudos):
    total = sum(p["fim"] - p["inicio"] for p in palavras)
    dentro = sum(max(0.0, min(p["fim"], b) - max(p["inicio"], a)) for p in palavras for a, b in mudos)
    return round(dentro / total, 3) if total else 0.0


def problemas(parte):
    if parte <= FALA_NO_SILENCIO_MAXIMA:
        return []
    return [f"{parte:.0%} da legenda cai em silêncio: a transcrição deve estar fora de sincronia; rode sem --transcricao para o Whisper ouvir o vídeo"]
