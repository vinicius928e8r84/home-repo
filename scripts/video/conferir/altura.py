import numpy as np

from scripts.video.conferir.base import LIMITES, TAXA
from scripts.video.conferir.cortes import pecas_no_video
from scripts.video.conferir.sincronia import FPS, ler_trecho
from scripts.video.montar.plano import plano
from scripts.video.montar.ritmo import teto_de_palavras
from scripts.video.montar.velocidade import velocidade_em


def tom_mediano(x, sr):
    import parselmouth

    som = parselmouth.Sound(np.asarray(x, dtype=np.float64), sampling_frequency=float(sr))
    hz = som.to_pitch(time_step=0.01, pitch_floor=75, pitch_ceiling=350).selected_array["frequency"]
    hz = hz[hz > 0]
    return float(np.median(hz)) if len(hz) > 30 else None


def pecas_para_o_tom(c, quantas=10):
    segs = [s for s in pecas_no_video(c.parte) if s["n"] >= 90 and "cob" not in s]
    passo = max(1, len(segs) // quantas)
    return segs[::passo][:quantas]


def medir_tom(c):
    saida = []
    for q in pecas_para_o_tom(c):
        vel = velocidade_em(c.parte, q["t"])
        fonte = c.parte.fontes[q["fonte"]]
        ini = max(q.get("a", q["f0"] / FPS), q["f0"] / FPS) + 0.3
        d = min(4.0, (q["f0"] + q["n"]) / FPS - ini - 0.3)
        if d < 1.5:
            continue
        original, sr = ler_trecho(fonte.mic, ini, ini + d)
        v0 = q["v0"] + (ini - q["f0"] / FPS) / vel
        final = c.voz()[int(v0 * TAXA):int((v0 + d / vel) * TAXA)]
        a, b = tom_mediano(original, sr), tom_mediano(final, TAXA)
        if a and b:
            saida.append((v0, 12 * float(np.log2(b / a)), a, b))
    return saida


def conferir_altura(c):
    lim = LIMITES["fala"]
    medidas = medir_tom(c)
    if not medidas:
        c.rel.sem_medida("fala", "altura da voz igual à da gravação", "nenhuma peça deu tom medido nas duas pontas")
        return
    desvio = float(np.median([m[1] for m in medidas]))
    erro = [f"a voz do vídeo está {desvio:+.2f} semitons da gravação (mediana de {len(medidas)} peças), pedido até {lim['altura_maxima_st']}"] if abs(desvio) > lim["altura_maxima_st"] else []
    c.rel.trava("fala", "velocidade com a altura da voz preservada", erro, f"altura da voz {desvio:+.2f} semitons da gravação (mediana de {len(medidas)} peças; sem preservar o tom, 1,09 vez daria +1,5)")


def velocidade_do_video(c):
    if c.parte is None:
        return None
    _, total = plano(c.parte)
    return total / c.duracao()


def conferir_velocidade(c, ppm):
    lim = LIMITES["fala"]
    real = velocidade_do_video(c)
    achados = []
    teto = c.parte.pd.regras.aceleracao_teto if c.parte is not None else None
    ppm_teto = teto_de_palavras(c.parte.pd) if c.parte is not None else lim["ppm_maximo"]
    if real is not None and teto is not None and real > teto + 0.005:
        achados.append(f"o vídeo corre {real:.3f} vezes a gravação, teto {teto}")
    if ppm is not None and ppm > ppm_teto:
        achados.append(f"{ppm} palavras por minuto, teto {ppm_teto}")
    vezes = f"{real:.3f} vez a gravação; " if real is not None else "velocidade contra a gravação não medida (sem --parte); "
    c.rel.trava("fala", f"ritmo: até {ppm_teto} palavras por minuto e nunca acima do teto de aceleração", achados, f"{vezes}{ppm if ppm is not None else 'sem'} palavras por minuto")
