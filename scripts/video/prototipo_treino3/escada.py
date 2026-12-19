from __future__ import annotations

TAMANHO = 3
SOBRA_MAXIMA = 4
ANTES_S = 0.04
DEPOIS_S = 0.07
FOLGA_S = {"longa": 0.6, "curta": 0.3, None: 0.3}


def em_fila(linhas: list[list[dict]]) -> list[dict]:
    saida: list[dict] = []
    for itens in linhas:
        saida.extend([*itens, {"quebra": True}])
    return saida[:-1]


def correntes(itens: list[dict]) -> list[dict]:
    saida: list[dict] = []
    n = 0
    for item in itens:
        if ("pausa" in item or "quebra" in item) and saida:
            saida[-1]["fecha"] = True
        if "t" not in item:
            continue
        if "elo" in item and saida:
            saida[-1]["ate"] = n + 1
            saida[-1].pop("fecha", None)
        else:
            saida.append({"de": n, "ate": n + 1})
        n += 1
    return saida


def grupos(itens: list[dict], tamanho: int = TAMANHO) -> list[list[int]]:
    saida: list[list[int]] = []
    fechados: set[int] = set()
    aberto = False
    for corrente in correntes(itens):
        if aberto and corrente["ate"] - saida[-1][0] <= tamanho:
            saida[-1][1] = corrente["ate"]
        else:
            saida.append([corrente["de"], corrente["ate"]])
        aberto = "fecha" not in corrente
        if not aberto:
            fechados.add(corrente["ate"])
    juntos: list[list[int]] = []
    for de, ate in saida:
        if ate - de == 1 and juntos and juntos[-1][1] not in fechados and ate - juntos[-1][0] <= SOBRA_MAXIMA:
            juntos[-1][1] = ate
        else:
            juntos.append([de, ate])
    return juntos


def fatias(tempos: list[dict], duracao: float) -> list[list[float]]:
    colado = ANTES_S + DEPOIS_S
    saida = []
    for n, t in enumerate(tempos):
        antes = t["ini"] - tempos[n - 1]["fim"] if n else None
        depois = tempos[n + 1]["ini"] - t["fim"] if n + 1 < len(tempos) else None
        de = max(0.0, t["ini"] - ANTES_S) if antes is None or antes >= colado else t["ini"] - antes / 2
        ate = min(duracao, t["fim"] + DEPOIS_S) if depois is None or depois >= colado else t["fim"] + depois / 2
        saida.append([round(de, 3), round(ate, 3)])
    return saida


def pausa_do_fim(itens: list[dict]) -> float:
    depois = []
    for item in itens:
        depois = [] if "t" in item else [*depois, item]
    marcadas = [i["pausa"] for i in depois if "pausa" in i]
    return FOLGA_S[marcadas[-1] if marcadas else None]
