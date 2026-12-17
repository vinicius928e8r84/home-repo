import re

from scripts.video.mapa import formas

TRIO = 3
PALAVRA = re.compile(r"[a-z0-9à-ÿ]+")


def palavras(texto):
    achadas = PALAVRA.findall(texto.lower().replace("'", "").replace("’", ""))
    return [p[:-1] if len(p) > TRIO and p.endswith("s") else p for p in achadas]


def trechos(texto):
    lista = palavras(texto)
    if len(lista) <= TRIO:
        return [lista] if lista else []
    return [lista[i:i + TRIO] for i in range(len(lista) - TRIO + 1)]


def onde(falado, trecho, desde):
    for i in range(desde, len(falado) - len(trecho) + 1):
        if falado[i:i + len(trecho)] == trecho:
            return i
    return None


def primeira(falado, texto, desde):
    achadas = [onde(falado, trecho, desde) for trecho in trechos(texto)]
    return min((a for a in achadas if a is not None), default=None)


def nomeadas(pecas):
    com_nome = [f for f in pecas if formas.texto(f) and isinstance(f.get("meta", {}).get("passo"), int)]
    return sorted(com_nome, key=lambda f: f["meta"]["passo"])


def na_ordem(falado, textos):
    estados = {0: ()}
    for i, texto in enumerate(textos):
        novos = dict(estados)
        for cursor, mantidas in estados.items():
            achada = primeira(falado, texto, cursor)
            if achada is not None and len(mantidas) >= len(novos.get(achada, ())):
                novos[achada] = mantidas + (i,)
        estados = novos
    return set(max(estados.values(), key=len))


def do_quadro(falado, pecas):
    achados, textos = [], [formas.texto(forma) for forma in pecas]
    mantidas = na_ordem(falado, textos)
    for i, forma in enumerate(pecas):
        rotulo = f"{formas.nome(forma)} (passo {forma['meta']['passo']})"
        if primeira(falado, textos[i], 0) is None:
            achados.append(f"{rotulo}: nenhuma fala cita a peça. Conserto: fale a peça na cena, ou tire o rótulo dela do mapa")
        elif i not in mantidas:
            achados.append(f"{rotulo}: a fala que cita a peça está fora da ordem dos passos. Conserto: ponha o passo da peça na ordem em que ela é falada")
    return achados


def peca_tem_fala(documento, falas):
    falado = palavras(" ".join(falas))
    return [achado for quadro in formas.quadros(documento) for achado in do_quadro(falado, nomeadas(formas.pecas(documento, quadro)))]
