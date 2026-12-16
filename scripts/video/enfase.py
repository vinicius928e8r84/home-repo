import math
from itertools import combinations
from statistics import median

from scripts.video.fala import normalizar
from scripts.video.limiares import LIMIARES

F = LIMIARES["forte"]
JANELA = F["janela_de_palavras"]
APOIOS = ("energia", "duracao")


def lado(palavras, i, passo, maximo):
    achadas, j = [], i
    while len(achadas) < maximo and 0 <= j + passo < len(palavras):
        antes, depois = sorted((palavras[j], palavras[j + passo]), key=lambda p: p["inicio"])
        if depois["inicio"] - antes["fim"] >= F["quebra_na_pausa_s"]:
            break
        j += passo
        achadas.append(palavras[j])
    return achadas


def vizinhas(palavras, i):
    return lado(palavras, i, -1, JANELA) + lado(palavras, i, 1, JANELA)


def corrida(palavras, i):
    return lado(palavras, i, -1, len(palavras))[::-1] + [palavras[i]] + lado(palavras, i, 1, len(palavras))


def meio(palavra):
    return (palavra["inicio"] + palavra["fim"]) / 2


def semitons(palavra):
    return 12 * math.log2(palavra["tom_max_hz"])


def inclinacao(palavras):
    pontos = sorted((meio(p), semitons(p)) for p in palavras if p.get("tom_max_hz"))
    if len(pontos) < F["palavras_para_a_linha"]:
        return 0.0
    declives = [(y2 - y1) / (x2 - x1) for (x1, y1), (x2, y2) in combinations(pontos, 2) if x2 - x1 >= F["distancia_minima_na_linha_s"]]
    return min(median(declives), 0.0) if declives else 0.0


def altura_sobre_a_linha(palavras, i):
    vizinhos = [v for v in vizinhas(palavras, i) if v.get("tom_max_hz")]
    if not palavras[i].get("tom_max_hz") or not vizinhos:
        return None
    declive = inclinacao(corrida(palavras, i))

    def residuo(palavra):
        return semitons(palavra) - declive * meio(palavra)

    return residuo(palavras[i]) - median(residuo(v) for v in vizinhos)


def eixo_sobre_vizinhas(palavras, i, campo):
    valores = [v[campo] for v in vizinhas(palavras, i) if v.get(campo) is not None]
    if palavras[i].get(campo) is None or not valores:
        return None
    return palavras[i][campo] - median(valores) if campo == "energia_max_db" else palavras[i][campo] / median(valores)


def proeminencias(palavras, i):
    return {
        "altura": altura_sobre_a_linha(palavras, i),
        "energia": eixo_sobre_vizinhas(palavras, i, "energia_max_db"),
        "duracao": eixo_sobre_vizinhas(palavras, i, "duracao_s"),
    }


def passou(proeminencia, limiar):
    return proeminencia is not None and bool(proeminencia >= limiar)


def saiu_forte(palavras, i):
    prom = proeminencias(palavras, i)
    if prom["altura"] is None:
        return None
    if not passou(prom["altura"], F["altura_acima_da_linha_st"]):
        return False
    medidos = [prom[eixo] for eixo in APOIOS if prom[eixo] is not None]
    if not medidos:
        return None
    limiares = {"energia": F["energia_acima_db"], "duracao": F["duracao_acima_vezes"]}
    return bool(sum(passou(prom[eixo], limiares[eixo]) for eixo in APOIOS) >= F["apoios_minimos"])


def avaliar(grupos, fortes):
    alvo = {normalizar(f) for f in fortes}
    veredictos = []
    for palavras in grupos:
        for i, p in enumerate(palavras):
            if normalizar(p["palavra"]) in alvo:
                veredictos.append((p, saiu_forte(palavras, i)))
    return veredictos


def enfase_pct(grupos, fortes):
    avaliadas = [v for _, v in avaliar(grupos, fortes) if v is not None]
    if not avaliadas:
        return None
    return round(100 * sum(avaliadas) / len(avaliadas))
