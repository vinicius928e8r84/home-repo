from difflib import SequenceMatcher

from scripts.video.revisar_roteiro.ler import FALADAS, ErroDeRoteiro, frases, limpo

PARECIDA = 0.5
QUASE_TUDO = 0.5


def texto_de(item):
    return (limpo(item["en"]), limpo(item["pt"]))


def fala_corrida(cena):
    return " ".join(limpo(i["en"]) for i in frases(cena)).lower().split()


def parecenca(a, b):
    return SequenceMatcher(None, fala_corrida(a), fala_corrida(b), autojunk=False).ratio()


def pares(novas, velhas):
    por_id = {c["id"]: c for c in velhas}
    achados = {c["id"]: por_id.pop(c["id"]) for c in novas if c["id"] in por_id}
    for nova in (c for c in novas if c["id"] not in achados):
        notas = sorted(((parecenca(nova, velha), velha["id"]) for velha in por_id.values()), reverse=True)
        if notas and notas[0][0] >= PARECIDA:
            achados[nova["id"]] = por_id.pop(notas[0][1])
    return achados, list(por_id.values())


def linhas(cena):
    return [(parte["tipo"], item) for parte in cena["partes"] for item in parte["itens"]]


def marcar_itens(nova, velha):
    a, b = linhas(velha), linhas(nova)
    casar = SequenceMatcher(None, [(t, *texto_de(i)) for t, i in a], [(t, *texto_de(i)) for t, i in b], autojunk=False)
    for acao, a1, a2, b1, b2 in casar.get_opcodes():
        if acao == "equal":
            continue
        for _, item in b[b1:b2]:
            item["mudou"] = True
        alvo = b[min(b1, len(b) - 1)][1]
        alvo["antes"] = alvo.get("antes", []) + [{"en": i["en"], "pt": i["pt"]} for _, i in a[a1:a2]]
    mudadas = sum(1 for tipo, item in b if tipo in FALADAS and item.get("mudou"))
    return mudadas / len(frases(nova))


def partes_faladas(cena):
    return [{"en": i["en"], "pt": i["pt"]} for i in frases(cena)]


def comparar(novo, velho):
    achados, saiu = pares(novo["cenas"], velho["cenas"])
    for cena in novo["cenas"]:
        velha = achados.get(cena["id"])
        if velha is None:
            cena["estado"] = "nova"
            continue
        cena["estado"] = "igual" if velha["sha"] == cena["sha"] else "mudou"
        if cena["estado"] == "mudou":
            cena["reescrita"] = marcar_itens(cena, velha) > QUASE_TUDO
            cena["antes"] = partes_faladas(velha)
    return [{"en": c["en"], "pt": c["pt"], "antes": partes_faladas(c)} for c in saiu]


def igual(a, b):
    return limpo(a).lower() == limpo(b).lower()


def escolhidos(roteiro, trechos):
    itens = [item for cena in roteiro["cenas"] for item in frases(cena)]
    for trecho in trechos:
        quantas = len(trecho["frases"])
        inicios = [i for i in range(len(itens) - quantas + 1)
                   if all(igual(itens[i + k]["en"], f) for k, f in enumerate(trecho["frases"]))]
        if not quantas or not inicios:
            raise ErroDeRoteiro(f"o trecho escolhido {trecho['nome']!r} não está igual no roteiro")
        for item in itens[inicios[0]:inicios[0] + quantas]:
            item["escolhido"] = True
        itens[inicios[0]]["escolhido_inicio"] = True


def textos(cena):
    return [t for parte in cena["partes"] for item in parte["itens"] for t in texto_de(item) if t]


def nota_atendida(nota, cenas, feitos):
    trechos = [limpo(p["texto"]) for p in nota.get("pedacos", [])]
    onde = next((c for c in cenas if c["id"] == nota["cena"]), None)
    igual_ainda = onde is not None and (onde.get("estado") == "igual" if not trechos else all(any(t in texto for texto in textos(onde)) for t in trechos))
    return {"n": nota["n"], "tipo": nota["tipo"], "texto": nota.get("texto", ""), "trecho": nota.get("trecho", ""),
            "cena": onde["id"] if onde else None, "titulo": nota.get("titulo", ""), "igual": igual_ainda, "feito": feitos.get(str(nota["n"]))}


def rodada_anterior(roteiro, velho, pacote, feitos):
    achados, _ = pares(roteiro["cenas"], velho["cenas"])
    de_para = {velha["id"]: nova for nova, velha in achados.items()}
    sobra = sorted(set(feitos) - {str(n["n"]) for n in pacote["notas"]})
    if sobra:
        raise ErroDeRoteiro(f"o --feitos responde a notas que não existem: {', '.join(sobra)}")
    pedidos = [nota_atendida({**n, "cena": de_para.get(n["cena"])}, roteiro["cenas"], feitos) for n in pacote["notas"]]
    aprovadas = {de_para.get(i) for i in pacote.get("aprovadas", [])}
    return pedidos, [c["id"] for c in roteiro["cenas"] if c["id"] in aprovadas and c.get("estado") == "igual"]
