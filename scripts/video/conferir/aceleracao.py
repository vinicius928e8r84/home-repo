from scripts.video.conferir.base import LIMITES
from scripts.video.conferir.altura import velocidade_do_video
from scripts.video.montar import aceleracao
from scripts.video.montar.plano import plano

GRUPO = "fala"


def velocidade_declarada(P):
    segs, total = plano(P)
    fps, base = P.pd.quadro.fps, P.pd.ritmo.velocidade
    dur = {}
    for s in segs:
        dur[s["k"]] = dur.get(s["k"], 0.0) + s["n"] / fps
    sobra = max(0.0, total - sum(dur.values()))
    tempo = sum(d / float(P.trechos[k].get("velocidade", base)) for k, d in dur.items()) + sobra / base
    return total / tempo if tempo else base


def diferenca_do_video(declarada, real, tolerancia):
    if real is None or abs(real - declarada) <= tolerancia + 1e-9:
        return []
    return [f"o vídeo corre {real:.3f} vez a gravação e a lista de cortes diz {declarada:.3f}: a velocidade de cada trecho não é a que está na lista"]


def conferir_aceleracao(c):
    nome = "aceleração por trecho"
    if c.parte is None:
        c.rel.sem_medida(GRUPO, nome, "sem a lista de cortes (--parte) não sei a velocidade de cada trecho")
        return
    P = c.parte
    teto, mediana = aceleracao.limites(P)
    vels = aceleracao.velocidades(P)
    c.rel.trava(GRUPO, f"{nome}: nenhum trecho acima de {teto:.2f} vez e a mediana até {mediana:.2f}", aceleracao.julgar(vels, teto, mediana), aceleracao.resumo(vels))
    declarada = velocidade_declarada(P)
    real = velocidade_do_video(c)
    c.rel.trava(GRUPO, "o vídeo corre a velocidade que a lista de cortes diz", diferenca_do_video(declarada, real, LIMITES["fala"]["aceleracao_media_tolerancia"]),
                f"{real:.3f} vez a gravação no vídeo, {declarada:.3f} na lista" if real is not None else f"{declarada:.3f} na lista")
