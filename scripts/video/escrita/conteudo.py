import re

from scripts.video.escrita import leitura

LADO = "conteudo"
CENA = re.compile(r"^### ", re.M)


def vale(caminho, tipo):
    return tipo == "roteiro" and str(caminho).endswith(".md")


def sem_traducao(texto):
    return "\n".join("" if leitura.TRADUCAO.match(linha) else linha for linha in leitura.COMENTARIO.sub("", texto).split("\n"))


def cenas(texto):
    return {bloco.split("\n", 1)[0].strip(): " ".join(bloco.split()) for bloco in CENA.split(sem_traducao(texto))[1:]}


def mudaram(texto, antes):
    velhas = cenas(antes) if antes else {}
    return {titulo for titulo, corpo in cenas(texto).items() if velhas.get(titulo) != corpo}


def cena_da(frase, texto):
    return next((titulo for titulo, corpo in cenas(texto).items() if " ".join(frase.split()) in corpo), "")


def so_das_que_mudaram(revisao, texto, novas):
    def fica(item):
        cena = cena_da(item.frase, texto)
        return not cena or cena in novas

    respostas = tuple(r for r in revisao.respostas if r.resposta != "nao" or fica(r))
    return revisao._replace(respostas=respostas, achados=[a for a in revisao.achados if fica(a)])


def frases(texto):
    return [leitura.Frase(f"cena “{titulo}”", corpo) for titulo, corpo in cenas(texto).items()]
