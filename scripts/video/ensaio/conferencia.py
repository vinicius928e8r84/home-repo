import os

from scripts.video.ensaio import config

TIPOS = ("palavras", "tres", "blocos", "fortes")
TOLERANCIA_S = 0.0005


def ponta_firme(corte, t):
    if abs(corte["t"] - t) <= TOLERANCIA_S:
        return True
    return corte["silencio"] and corte["de"] - TOLERANCIA_S <= t <= corte["ate"] + TOLERANCIA_S


def corte_firme(cortes, t):
    return any(c["ok"] and ponta_firme(c, t) for c in cortes)


def fatias_da_frase(frase):
    itens = [(tipo, f) for tipo in TIPOS for f in frase.get(tipo) or []]
    if frase.get("frase"):
        itens.append(("frase", frase["frase"]))
    return itens


def falhas_da_frase(frase, cortes, onde):
    falhas = []
    for tipo in TIPOS:
        if not frase.get(tipo):
            falhas.append(f"{onde}: falta a fatia {tipo}")
    for tipo, f in fatias_da_frase(frase):
        for ponta in (f["a"], f["b"]):
            if not corte_firme(cortes, ponta):
                falhas.append(f"{onde}: a fatia {tipo} {f['t']!r} termina em {ponta} s, que não é um corte conferido")
        if f["b"] <= f["a"]:
            falhas.append(f"{onde}: a fatia {tipo} {f['t']!r} termina antes de começar")
    return falhas


def falhas_do_jeito(trecho_id, jeito, dados, pasta):
    onde = f"{trecho_id} ({jeito})"
    if not dados.get("frases") or not dados.get("cortes"):
        return [f"{onde}: sem fatias"]
    falhas = []
    if not os.path.exists(os.path.join(pasta, "audio", dados["audio"])):
        falhas.append(f"{onde}: o áudio {dados['audio']} não existe")
    for numero, frase in enumerate(dados["frases"], 1):
        falhas += falhas_da_frase(frase, dados["cortes"], f"{onde} f{numero}")
    return falhas


def falhas_do_trecho(trecho, pasta):
    falhas = []
    for jeito in config.JEITOS:
        dados = (trecho.get("jeitos") or {}).get(jeito)
        falhas += falhas_do_jeito(trecho["id"], jeito, dados, pasta) if dados else [f"{trecho['id']}: falta o jeito {jeito}"]
    return falhas


def conferir(dados, pasta):
    trechos = dados.get("trechos") or []
    if not trechos:
        return ["o ensaio não tem nenhum trecho"]
    return [f for trecho in trechos for f in falhas_do_trecho(trecho, pasta)]
