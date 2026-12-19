import functools
import os

from scripts.video.roteiro_cenas import frases_de
from scripts.video.roteiro_sintaxe import analisar
from scripts.video.roteiro_termos import Achado

PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "acoes")
MARCAS = (("such", "as"), ("for", "example"), ("for", "instance"), ("e.g.",), ("like",), ("say",), ("including",))
SUFIXOS_DE_ACAO = ("tion", "sion", "ment", "ance", "ence", "ing", "ure")
CABECAS_DE_ITEM = frozenset({"NOUN", "PROPN"})
MINIMO_SEM_MARCA = 3


@functools.lru_cache(maxsize=1)
def acoes():
    palavras = set()
    for nome in sorted(os.listdir(PASTA)):
        with open(os.path.join(PASTA, nome), encoding="utf-8") as arquivo:
            palavras.update(linha.strip() for linha in arquivo if linha.strip())
    return frozenset(palavras)


def e_acao(item):
    if any(t.pos_ == "VERB" for t in item.subtree):
        return True
    cabeca = item.lemma_.lower() if item.lemma_ else item.text.lower()
    return cabeca in acoes() or item.text.lower() in acoes() or (len(item.text) > 6 and item.text.lower().endswith(SUFIXOS_DE_ACAO))


def itens_da_lista(cabeca):
    achados = [cabeca]
    atual = cabeca
    while True:
        seguinte = [c for c in atual.children if c.dep_ in ("conj", "appos") and c.pos_ in CABECAS_DE_ITEM]
        if not seguinte:
            return achados
        achados.append(seguinte[0])
        atual = seguinte[0]


def inicio_da_marca(doc):
    palavras = [t.text.lower() for t in doc]
    for n in range(len(doc)):
        for marca in MARCAS:
            if tuple(palavras[n:n + len(marca)]) != marca:
                continue
            if marca == ("like",) and not (doc[n].pos_ == "ADP" and (doc[n].head.pos_ in CABECAS_DE_ITEM or (n and doc[n - 1].text == ","))):
                continue
            if marca == ("say",) and not (n + 1 < len(doc) and doc[n + 1].text == ","):
                continue
            return n + len(marca)
    return None


def cabeca_do_item(doc, inicio):
    for t in doc[inicio:]:
        if t.pos_ in ("DET", "PUNCT", "ADJ", "ADV", "PRON", "NUM"):
            continue
        if t.pos_ == "VERB":
            return None
        if t.pos_ in CABECAS_DE_ITEM:
            while t.dep_ in ("compound", "nmod") and t.head.pos_ in CABECAS_DE_ITEM and t.head.i > t.i:
                t = t.head
            return t
    return None


def pobjs_da_preposicao(prep):
    return [f for f in prep.children if f.dep_ == "pobj" and f.pos_ in CABECAS_DE_ITEM]


def preposicoes_repetidas(doc):
    grupos = {}
    for prep in (t for t in doc if t.dep_ == "prep" and t.pos_ == "ADP"):
        grupos.setdefault((prep.text.lower(), prep.head.i), []).extend(pobjs_da_preposicao(prep))
    return [sorted(itens, key=lambda x: x.i) for itens in grupos.values() if len(itens) >= MINIMO_SEM_MARCA]


def listas_da_frase(doc):
    inicio = inicio_da_marca(doc)
    if inicio is not None:
        cabeca = cabeca_do_item(doc, inicio)
        return [itens_da_lista(cabeca)] if cabeca is not None else []
    return preposicoes_repetidas(doc)


def nome_do_item(item):
    inicio = min([c.i for c in item.lefts if c.dep_ in ("det", "compound", "nmod", "amod")] + [item.i])
    return item.doc[inicio:item.i + 1].text


def sao_de_categoria(lista):
    return [item for item in lista if not e_acao(item)]


def frase_do_exemplo(texto):
    return analisar(texto.strip())


def exemplos(cenas):
    achados = []
    for onde, texto in frases_de(cenas):
        doc = frase_do_exemplo(texto)
        for lista in listas_da_frase(doc):
            soltos = sao_de_categoria(lista)
            if soltos:
                nomes = ", ".join(nome_do_item(i) for i in soltos)
                achados.append(Achado(onde, "exemplo-concreto", f"exemplo que é só categoria, sem ação com efeito real: {nomes}. Diga a ação (charging a card, sending an email, running a migration): {texto}"))
                break
    return achados
