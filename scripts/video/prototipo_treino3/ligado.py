from __future__ import annotations

import re

LIGADO_ATE_S = 0.05
FLAP_ATE_S = 0.04
ANTES_DO_T_S = 0.1
DEPOIS_DO_T_S = 0.06
PONTUACAO = ".,?!:;"


class VozDesalinhada(ValueError):
    pass


def forma(texto: str) -> str:
    return re.sub(r"[^a-z0-9']", "", texto.lower().replace("’", "'")).strip("'")


def palavras(itens: list[dict]) -> list[dict]:
    return [i for i in itens if "t" in i]


def casar(itens: list[dict], marcas: list[dict]) -> list[dict]:
    ditas = [forma(m["t"]) for m in marcas]
    escritas = [forma(p["t"]) for p in palavras(itens)]
    if ditas != escritas:
        raise VozDesalinhada(f"a voz disse {' '.join(ditas)!r} e as marcas dizem {' '.join(escritas)!r}")
    return [{"ini": m["ini"], "fim": m["fim"]} for m in marcas]


def fronteiras(itens: list[dict], marcas: list[dict]) -> list[dict]:
    tempos = casar(itens, marcas)
    saida = []
    n = -1
    pausa = False
    anterior = None
    for item in itens:
        if "pausa" in item:
            pausa = True
        if "t" not in item:
            continue
        n += 1
        if anterior is not None:
            tipo = "elo" if "elo" in item else "pausa" if pausa else "nada"
            vao = round(tempos[n]["ini"] - tempos[n - 1]["fim"], 3)
            saida.append({"i": n - 1, "tipo": tipo, "par": f"{limpa(anterior['t'])} {limpa(item['t'])}", "vao_s": vao})
        anterior = item
        pausa = False
    return saida


def limpa(texto: str) -> str:
    return texto.strip(PONTUACAO)


def soltos(lista: list[dict]) -> list[dict]:
    return [f for f in lista if f["tipo"] == "elo" and f["vao_s"] >= LIGADO_ATE_S]


def termina_em_flap(palavra: dict) -> bool:
    partes = [p for p in palavra["p"] if p[1].strip(PONTUACAO)]
    return bool(partes) and partes[-1][0] == "flap"


def sem_voz_s(curvas: dict, de: float, ate: float, passo_s: float = 0.01) -> float:
    maior = seguidos = 0
    for t, hz in zip(curvas["tom_t"], curvas["tom_hz"]):
        if de <= t <= ate:
            seguidos = seguidos + 1 if hz == 0 else 0
            maior = max(maior, seguidos)
    return round(maior * passo_s, 3)


def flaps(itens: list[dict], marcas: list[dict], curvas: dict) -> list[dict]:
    tempos = casar(itens, marcas)
    ps = palavras(itens)
    saida = []
    for n, (a, b) in enumerate(zip(ps, ps[1:])):
        if "elo" in b and termina_em_flap(a):
            mudo = sem_voz_s(curvas, tempos[n]["fim"] - ANTES_DO_T_S, tempos[n + 1]["ini"] + DEPOIS_DO_T_S)
            saida.append({"i": n, "par": f"{limpa(a['t'])} {limpa(b['t'])}", "sem_voz_s": mudo, "flap": mudo <= FLAP_ATE_S})
    return saida


def resumo(frases: list[dict]) -> dict:
    elos = [dict(f, frase=fr["id"]) for fr in frases for f in fr["fronteiras"] if f["tipo"] == "elo"]
    pausas = [f for fr in frases for f in fr["fronteiras"] if f["tipo"] == "pausa"]
    batidas = [dict(f, frase=fr["id"]) for fr in frases for f in fr.get("flaps", [])]
    return {
        "limiar_s": LIGADO_ATE_S,
        "elos": len(elos),
        "ligados": len(elos) - len(soltos(elos)),
        "soltos": soltos(elos),
        "pausas": len(pausas),
        "pausas_com_silencio": sum(1 for f in pausas if f["vao_s"] >= LIGADO_ATE_S),
        "flap_limiar_s": FLAP_ATE_S,
        "flaps": len(batidas),
        "flaps_ditos": sum(1 for f in batidas if f["flap"]),
        "flaps_medidos": batidas,
    }
