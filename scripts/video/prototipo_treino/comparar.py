from scripts.video import enfase, prosodia, roteiro
from scripts.video.fala import CERTEZA_MINIMA, normalizar
from scripts.video.limiares import LIMIARES
from scripts.video.prototipo_treino import curva

PAUSA_S = LIMIARES["pausas"]["entre_blocos_s"]
MEDIDAS = ("forte", "pausas", "contorno", "tom_faixa_st", "ppm")
NAO_ACHADA = "menos de 70% das palavras do trecho foram ouvidas; a prosódia não foi medida"
EQUIVALENTES = {"ok": "okay"}


def faixa_valida(frase, de, ate):
    return isinstance(de, int) and isinstance(ate, int) and 0 <= de < ate <= len(frase["palavras"])


def blocos_do_trecho(frase, de, ate):
    fins = [i + 1 - de for i in frase["pausas"] if de <= i < ate - 1]
    textos = [p["t"] for p in frase["palavras"][de:ate]]
    return [" ".join(textos[a:b]) for a, b in zip([0, *fins], [*fins, len(textos)])]


def entrada_do_trecho(frase, de, ate):
    palavras = frase["palavras"]
    return {
        "frase": " ".join(p["t"] for p in palavras[de:ate]),
        "forte": [palavras[i]["forma"] for i in frase["fortes"] if de <= i < ate],
        "blocos": blocos_do_trecho(frase, de, ate),
        "entonacao": frase["mapa"]["entonacao"] if ate == len(palavras) else None,
    }


def do_modelo(frase, de, ate):
    return [{**p, "palavra": p["t"]} for p in frase["palavras"][de:ate]]


def resumo(avaliada):
    if avaliada is None:
        return None
    campos = (*MEDIDAS, "notas", "pontos", "pontos_por_medida", "cor", "achado")
    return {c: avaliada[c] for c in campos}


def forma_dita(palavra):
    forma = normalizar(palavra["palavra"])
    return EQUIVALENTES.get(forma, forma)


def estado_da_certeza(certeza):
    return "clara" if certeza >= CERTEZA_MINIMA else "fraca"


def palavra_exata(alvo, j, ditas):
    dita = ditas[j]
    medidas = {c: dita.get(c) for c in ("curva", "tom_st", "tom_ini_hz", "tom_fim_hz", "energia_max_db")}
    return {
        "t": alvo["t"], "estado": estado_da_certeza(dita["certeza"]), "dito": dita["palavra"], "certeza": dita["certeza"],
        "inicio": dita["inicio"], "fim": dita["fim"], **medidas, "forte": enfase.saiu_forte(ditas, j), "posicao": j,
    }


def palavra_comparada(alvo, trecho, ditas):
    if trecho is None:
        return {"t": alvo["t"], "estado": "faltou"}
    if trecho[1] - trecho[0] == 1 and forma_dita(ditas[trecho[0]]) == alvo["forma"]:
        return palavra_exata(alvo, trecho[0], ditas)
    ouvidas = ditas[trecho[0]:trecho[1]]
    return {
        "t": alvo["t"], "estado": "trocada", "dito": " ".join(p["palavra"] for p in ouvidas),
        "certeza": min(p["certeza"] for p in ouvidas), "inicio": ouvidas[0]["inicio"], "fim": ouvidas[-1]["fim"],
        "trecho": list(trecho),
    }


def soltar_coladas(alvo, palavras, ditas):
    grupos = {}
    for i, palavra in enumerate(palavras):
        if palavra["estado"] == "trocada":
            grupos.setdefault(tuple(palavra["trecho"]), []).append(i)
    for (j1, j2), indices in grupos.items():
        if "".join(alvo[i]["forma"] for i in indices) == "".join(forma_dita(p) for p in ditas[j1:j2]):
            for i in indices:
                palavras[i].update(estado=estado_da_certeza(palavras[i]["certeza"]), colada=True)
    return palavras


def pausas_ditas(palavras):
    pares = enumerate(zip(palavras, palavras[1:]))
    return [i for i, (a, b) in pares if "inicio" in a and "inicio" in b and b["inicio"] - a["fim"] >= PAUSA_S]


def a_mais(trechos, ditas):
    usadas = {j for t in trechos if t for j in range(*t)}
    return [p["palavra"] for j, p in enumerate(ditas) if j not in usadas]


def comparar(ditas, curvas, pedido):
    frase, (de, ate) = pedido["frase"], pedido["faixa"]
    alvo = frase["palavras"][de:ate]
    ditas = [p for p in ditas if normalizar(p["palavra"])]
    curva.anexar(curvas, ditas)
    formas = [forma_dita(p) for p in ditas]
    trechos = roteiro.trecho_dito_de_cada_palavra([p["forma"] for p in alvo], formas)
    palavras = soltar_coladas(alvo, [palavra_comparada(a, t, ditas) for a, t in zip(alvo, trechos)], ditas)
    entrada = entrada_do_trecho(frase, de, ate)
    voce = resumo(prosodia.avaliar_frase([{**p, "palavra": f} for p, f in zip(ditas, formas)], entrada))
    return {
        "frase": frase["id"], "de": de, "ate": ate, "texto": entrada["frase"],
        "ouvido": " ".join(p["palavra"] for p in ditas),
        "palavras": palavras,
        "a_mais": a_mais(trechos, ditas),
        "pausas": [de + i for i in pausas_ditas(palavras)],
        "voce": voce,
        "modelo": resumo(prosodia.avaliar_frase(do_modelo(frase, de, ate), entrada)),
        "aviso": None if voce else NAO_ACHADA,
        "semelhanca": curva.semelhanca([a.get("tom_st") for a in alvo], [p.get("tom_st") for p in palavras]),
    }
