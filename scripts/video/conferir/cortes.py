from scripts.video.conferir import cache, memoria
from scripts.video.conferir.base import LIMITES
from scripts.video.montar import parte, plano as montagem
from scripts.video.montar.emenda import coladas
from scripts.video.montar.plano import plano
from scripts.video.montar.tempo import inicio_das_cenas
from scripts.video.montar.velocidade import saida


def usa_plano(fase, grupos):
    if fase == "ouvido":
        return "estilo" in grupos
    if fase == "mapa_parado":
        return True
    return fase == "imagem" and bool({"regras", "estilo", "sincronia", "fundo", "revelacao", "som", "fala"}.intersection(grupos))


def plano_da_parte(P):
    if getattr(P, "_plano", None):
        return P._plano
    pasta = getattr(P, "pasta_do_cache", "")
    if not pasta:
        return plano(P)

    def calcular():
        resultado = plano(P)
        return resultado, P.coberturas, P.motions, getattr(P, "_fatias_de_velocidade", None)

    dados = ("plano_de_cortes", memoria.identidade_da_parte(P), str(P.raiz), cache.assinatura_do_codigo(montagem, parte))
    resultado, P.coberturas, P.motions, fatias = cache.lembrar_json(pasta, [], dados, calcular)
    if fatias is not None:
        P._fatias_de_velocidade = tuple(fatias)
    P._plano = tuple(resultado)
    return P._plano


def enxerto_de_tom(seg, fps):
    if "tom" not in seg:
        return None
    return max(0.0, (seg["f0"] + seg["n"]) / fps - seg["tom"])


def trechos_no_video(P):
    segs, _ = plano_da_parte(P)
    fps = P.pd.quadro.fps
    por = {}
    for s, (colada, _) in zip(segs, coladas(segs, fps)):
        if not colada:
            por.setdefault(s["k"], []).append(s)
        elif s["k"] in por:
            antes = por[s["k"]][-1]
            por[s["k"]][-1] = {**s, **{c: antes[c] for c in ("t", "f0", "a", "tom_antes", "pre", "gravado_antes") if c in antes}, "n": antes["n"] + s["n"]}
    lista = []
    for k, ss in sorted(por.items()):
        t = P.trechos[k]
        prox = P.trechos[k + 1] if k + 1 < len(P.trechos) else None
        lista.append({
            "continua": prox is not None and prox["fonte"] == t["fonte"] and "tom" not in ss[-1] and abs(prox["inicio"] - t["fim"]) < LIMITES["bordas"]["continua_s"],
            "k": k, "num": k + 1, "cena": t["cena"], "emenda": t["emenda"], "tela": t["tela"], "texto": t["texto"],
            "t0": saida(P, ss[0]["t"]), "t1": saida(P, ss[-1]["t"] + ss[-1]["n"] / fps), "pre_plano": ss[0].get("pre"),
            "gravado_depois": ss[-1].get("gravado"), "gravado_antes": ss[0].get("gravado_antes"), "enxerto": enxerto_de_tom(ss[-1], fps),
            "internos": [(saida(P, s["t"]), ss[j]["fim"]) for j, s in enumerate(ss[1:])],
            "inicio_de_cena": k == 0 or P.trechos[k - 1]["cena"] != t["cena"],
        })
    return lista


def trocas_de_cena(P):
    segs, _ = plano_da_parte(P)
    ini = inicio_das_cenas(segs)
    return [saida(P, ini[c]) for c in sorted(ini)[1:]]


def pecas_no_video(P):
    segs, _ = plano_da_parte(P)
    fps = P.pd.quadro.fps
    return [{**s, "v0": saida(P, s["t"]), "v1": saida(P, s["t"] + s["n"] / fps)} for s in segs]
