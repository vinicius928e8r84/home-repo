import json
from datetime import timedelta

from scripts.coletor import guarda
from scripts.posts_x import conta, fila, texto
from scripts.posts_x.caminho import link

ARQUIVO = "saiu.jsonl"
JANELA = timedelta(days=28)
UM_DIA = timedelta(days=1)
NA_MAO = "fora do robô"


def _texto(pasta):
    caminho = pasta / ARQUIVO
    return caminho.read_text(encoding="utf-8") if caminho.exists() else ""


def ler(pasta):
    return [json.loads(linha) for linha in _texto(pasta).split("\n") if linha.strip()]


def recentes(pasta, agora, rede=fila.DO_X):
    for linha in ler(pasta):
        aqui = linha["rede"] == rede and (rede != fila.DO_X or linha["conta"] == conta.ARROBA)
        if aqui and agora - fila.momento(linha["quando"]) < JANELA:
            yield linha


def repetido(pasta, agora, chaves, peca):
    return any(linha["chave"] in chaves or (peca and linha["peca"] == peca) for linha in recentes(pasta, agora))


def _selo(escrito):
    return texto.selo(escrito.strip())


def anotado(pasta, agora, escrito):
    selo, chave = _selo(escrito), texto.igual(escrito)
    return any(linha["selo"] == selo if linha.get("selo") else linha["chave"] == chave for linha in recentes(pasta, agora))


def _linha(anotacao):
    if fila.rede_de(anotacao) != fila.DO_X:
        campos = {campo: anotacao[campo] for campo in ("quando", "rede", "conta", "peca", "chave", "id", "link")}
        return json.dumps(campos | {"por": "robo-redes"}, ensure_ascii=False) + "\n"
    campos = {"quando": anotacao["quando"], "rede": "x", "conta": conta.ARROBA, "peca": anotacao.get("peca")}
    campos |= {"chave": anotacao["chave"], "id": anotacao["id"], "link": link(anotacao["id"])}
    campos["por"] = "mao" if anotacao["caminho"] == NA_MAO else "robo-x"
    return json.dumps(campos, ensure_ascii=False) + "\n"


def registrar(estado, pasta):
    try:
        escritos = {(linha.get("rede"), linha.get("id")) for linha in ler(pasta)}
    except ValueError:
        return f"não consegui ler o {ARQUIVO}: o que saiu ainda não foi anotado nele"
    novas = [_linha(r) for r in estado["registro"] if r["situacao"] == "saiu" and (fila.rede_de(r), r["id"]) not in escritos]
    if not novas:
        return ""
    antes = _texto(pasta)
    if antes and not antes.endswith("\n"):
        antes += "\n"
    guarda.trocar(pasta / ARQUIVO, antes + "".join(novas))
    return ""


def _escrever(pasta, conteudo):
    guarda.trocar(pasta / ARQUIVO, conteudo)


def anotar_na_mao(pasta, quando, escrito, peca):
    antes = _texto(pasta)
    if antes and not antes.endswith("\n"):
        antes += "\n"
    campos = {"quando": quando, "rede": "x", "conta": conta.ARROBA, "peca": peca, "chave": texto.igual(escrito)}
    campos |= {"id": None, "link": None, "por": "mao", "selo": _selo(escrito)}
    _escrever(pasta, antes + json.dumps(campos, ensure_ascii=False) + "\n")


def _mais_perto(linha, achados, usados):
    def distancia(achado):
        return abs(fila.momento(achado[2]) - fila.momento(linha["quando"]))

    servem = [a for a in achados if a[0] == linha["chave"] and a[1] not in usados and distancia(a) < UM_DIA]
    return min(servem, key=distancia)[1] if servem else None


def completar(pasta, achados):
    linhas = ler(pasta)
    usados = {linha["id"] for linha in linhas if linha["rede"] == "x"}
    mudou = 0
    for linha in linhas:
        if linha["rede"] != "x" or linha["id"] is not None:
            continue
        numero = _mais_perto(linha, achados, usados)
        if numero:
            linha["id"], linha["link"] = numero, link(numero)
            usados.add(numero)
            mudou += 1
    if mudou:
        _escrever(pasta, "".join(json.dumps(linha, ensure_ascii=False) + "\n" for linha in linhas))
    return mudou
