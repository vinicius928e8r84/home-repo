import re

from scripts.video.montar.base import norm

ALGARISMO = re.compile(r"\d")


def destacada(w, destaques):
    if "chave" in w:
        return w["chave"]
    return bool(w.get("forte") or norm(w["w"]) in destaques or ALGARISMO.search(w["w"]))


def _palavra_do_mapa(lg, w, forte, ativa):
    e = lg.escala_falada
    if forte:
        corpo = "{\\1c" + lg.cor_forte + "&}" + w + "{\\1c" + lg.cor_cantada + "&}"
        return "{\\u1\\fscx" + str(e) + "\\fscy" + str(e) + "}" + corpo + "{\\u0\\fscx100\\fscy100}" if ativa else corpo
    if ativa:
        return "{\\u1\\1c" + lg.cor_caneta + "&\\fscx" + str(e) + "\\fscy" + str(e) + "}" + w + "{\\u0\\1c" + lg.cor_cantada + "&\\fscx100\\fscy100}"
    return w


def _palavra(lg, w, forte, ativa):
    if getattr(lg, "destaque", "lista") == "rotulos":
        return _palavra_do_mapa(lg, w, forte, ativa)
    if forte:
        corpo = "{\\1c" + lg.cor_forte + "&}" + w + "{\\1c" + lg.cor_cantada + "&}"
        return "{\\u1}" + corpo + "{\\u0}" if ativa else corpo
    if ativa:
        return "{\\u1\\1c" + lg.cor_caneta + "&}" + w + "{\\u0\\1c" + lg.cor_cantada + "&}"
    return w


def marcas(P, b, saida):
    destaques = {norm(x) for x in P.cfg.get("destaques", [])}
    return [(saida(P, w["t"]), w["w"], destacada(w, destaques)) for w in b]


def partes(lg, bloco):
    m = bloco["marcas"]
    n = len(m)
    saida = []
    for i in range(n):
        ini = bloco["ini"] if i == 0 else m[i][0]
        fim = bloco["fim"] if i == n - 1 else m[i + 1][0]
        texto = " ".join(_palavra(lg, w, f, j == i) for j, (_, w, f) in enumerate(m))
        entra = lg.fade_entra if i == 0 else 0
        sai = lg.fade_sai if i == n - 1 else 0
        saida.append((ini, max(fim, ini + 0.01), "{\\fad(" + f"{entra},{sai})" + "}" + texto))
    return saida
