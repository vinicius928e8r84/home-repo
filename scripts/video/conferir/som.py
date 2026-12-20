import re

import numpy as np

from scripts.video.conferir import cache
from scripts.video.conferir.base import LIMITES, TAXA, ErroDeConferencia, limiar_de_fala, mmss, rodar
from scripts.video.conferir.cortes import trechos_no_video

PASSO = 0.005


def loudness(video):
    cmd = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-threads", "2", "-i", str(video), "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"]
    r = rodar(cmd, capture_output=True, text=True)
    resumo = r.stderr[r.stderr.rfind("Summary:"):]
    integrado = re.findall(r"I:\s+(-?[\d.]+) LUFS", resumo)
    faixa = re.findall(r"LRA:\s+(-?[\d.]+) LU", resumo)
    pico = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", resumo)
    if not integrado:
        raise ErroDeConferencia("o ffmpeg não mediu o volume (ebur128)")
    return float(integrado[-1]), float(faixa[-1]) if faixa else None, float(pico[-1]) if pico else None


def pico_amostra(estereo):
    return float(20 * np.log10(max(float(np.abs(estereo).max()), 1e-9)))


def julgar_volume(lufs, pico):
    lim = LIMITES["som"]
    erros = []
    if abs(lufs - lim["lufs"]) > lim["tolerancia_lufs"]:
        erros.append(f"volume integrado {lufs:.1f} LUFS, pedido {lim['lufs']:.0f} ±{lim['tolerancia_lufs']:.0f}")
    altos = [f"pico {pico:.1f} dBFS"] if not pico < lim["pico_dbfs"] else []
    return erros, altos


def conferir_volume(c):
    lufs, faixa, pico_real = loudness(c.video)
    pico = max(pico_real if pico_real is not None else -99.0, pico_amostra(c.estereo()))
    erros, altos = julgar_volume(lufs, pico)
    c.rel.trava("som", "volume −14 LUFS ±1", erros, f"{lufs:.1f} LUFS medidos no arquivo (faixa de volume {faixa} LU)")
    c.rel.trava("som", "pico abaixo de −1 dBFS", altos, f"pico {pico:.1f} dBFS (verdadeiro e de amostra, o maior dos dois)")


def mediana_da_fala(seg, corte):
    fala = seg[seg >= corte]
    return float(np.median(fala)) if len(fala) > LIMITES["som"]["quadros_minimos"] else None


def nivel_por_trecho(c):
    db = c.db()
    corte = limiar_de_fala(db)
    saida = []
    for tr in trechos_no_video(c.parte):
        seg = db[int(tr["t0"] / PASSO):int(tr["t1"] / PASSO)]
        nivel = mediana_da_fala(seg, corte)
        if nivel is None and len(seg):
            nivel = mediana_da_fala(seg, limiar_de_fala(seg))
        saida.append((tr["num"], nivel, tr["t1"] - tr["t0"]))
    return saida


def conferir_salto(c):
    if c.parte is None:
        c.rel.sem_medida("som", "sem salto de volume entre trechos", "sem a lista de cortes (--parte) não sei onde cada trecho começa")
        return
    todos = cache.do_video(c, ("salto-de-volume", lambda: [(t["num"], t["t0"], t["t1"]) for t in trechos_no_video(c.parte)], (__file__,)), lambda: nivel_por_trecho(c))
    niveis = [n for n in todos if n[1] is not None]
    teto, minimo = LIMITES["som"]["salto_db"], LIMITES["som"]["trecho_sem_fala_s"]
    mudos = [f"trecho {n[0]} ({n[2]:.1f} s): sem fala que dê para medir" for n in todos if n[1] is None and n[2] >= minimo]
    saltos = [f"do trecho {a[0]} para o {b[0]}: {abs(b[1] - a[1]):.1f} dB (mediana da fala {a[1]:.1f} → {b[1]:.1f} dB)" for a, b in zip(niveis, niveis[1:]) if abs(b[1] - a[1]) > teto]
    maior = max((abs(b[1] - a[1]) for a, b in zip(niveis, niveis[1:])), default=0.0)
    c.rel.trava("som", f"sem salto de volume maior que {teto:.0f} dB entre trechos", saltos + mudos, f"maior diferença entre trechos vizinhos {maior:.1f} dB, em {len(niveis)} trechos")


def estalos(x, i0, i1):
    a, b = max(i0, 1), min(i1, len(x) - 1)
    if b <= a:
        return 0.0, 0.0
    d = np.abs(np.diff(x[a - 1:b + 1].astype(np.float64)))
    k = int(np.argmax(d))
    centro = a + k
    base = np.abs(np.diff(x[max(0, centro - 480):centro + 480].astype(np.float64)))
    base = np.sqrt((np.sum(base ** 2) - d[k] ** 2) / max(len(base) - 1, 1))
    return float(d[k]), float(d[k] / (base + 1e-5))


def conferir_emendas(c):
    if c.parte is None:
        c.rel.sem_medida("som", "emenda sem estalo nem pulo", "sem a lista de cortes (--parte) não sei onde estão as emendas")
        return
    lim, x = LIMITES["som"], c.voz()
    db, corte = c.db(), limiar_de_fala(c.db())
    janela = int(lim["estalo_janela_s"] * TAXA)
    pontos = [(tr["t0"], tr["num"]) for tr in trechos_no_video(c.parte)[1:]]
    pontos += [(t, tr["num"]) for tr in trechos_no_video(c.parte) for t, _ in tr["internos"]]
    achados = []
    for t, num in sorted(pontos):
        i = int(round(t * TAXA))
        amp, razao = estalos(x, i - janela, i + janela)
        if amp >= lim["estalo_minimo"] and razao >= lim["estalo_razao"]:
            achados.append(f"estalo na emenda de {mmss(t)} (trecho {num}): salto de {amp:.2f} na amplitude, {razao:.0f} vezes o normal em volta")
        m = int(round(lim["fala_na_emenda_s"] / PASSO))
        j = int(round(t / PASSO))
        if j - m >= 0 and j + m < len(db) and db[j - m] >= corte and db[j + m] >= corte and abs(db[j - m] - db[j + m]) > 2 * lim["salto_db"]:
            achados.append(f"corte dentro da fala em {mmss(t)} (trecho {num}): o volume pula {abs(db[j - m] - db[j + m]):.0f} dB entre 30 ms antes e 30 ms depois")
    c.rel.trava("som", "emendas sem estalo nem pulo", achados, f"{len(pontos)} emendas medidas no som do vídeo, nenhuma com estalo nem corte no meio da palavra")
