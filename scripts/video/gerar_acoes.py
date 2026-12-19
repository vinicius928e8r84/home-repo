import math
import os
import sys

PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "acoes")
ARQUIVOS = 3
CAMPOS = frozenset({"noun.act", "noun.event", "noun.process"})


def palavras():
    from nltk.corpus import wordnet

    achadas = set()
    for sentido in wordnet.all_synsets("n"):
        if sentido.lexname() not in CAMPOS:
            continue
        for lema in sentido.lemmas():
            nome = lema.name()
            if not nome.isalpha():
                continue
            if lema.count() > 0 or wordnet.synsets(nome.lower(), "n")[0] == sentido:
                achadas.add(nome.lower())
    return sorted(achadas)


def partes(lista):
    tamanho = math.ceil(len(lista) / ARQUIVOS)
    return ["".join(f"{p}\n" for p in lista[i * tamanho:(i + 1) * tamanho]) for i in range(ARQUIVOS)]


def escrever(pasta=PASTA):
    for numero, texto in enumerate(partes(palavras()), 1):
        with open(os.path.join(pasta, f"substantivos-{numero}.txt"), "w", encoding="utf-8", newline="\n") as arquivo:
            arquivo.write(texto)


if __name__ == "__main__":
    escrever(sys.argv[1] if len(sys.argv) > 1 else PASTA)
