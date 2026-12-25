import json
from datetime import timedelta

from scripts.coletor import guarda
from scripts.posts_x import conta, fila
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


def repetido(pasta, agora, chaves, peca):
    for linha in ler(pasta):
        aqui = (linha["rede"], linha["conta"]) == ("x", conta.ARROBA)
        if aqui and agora - fila.momento(linha["quando"]) < JANELA:
            if linha["chave"] in chaves or (peca and linha["peca"] == peca):
                return True
    return False


def _linha(anotacao):
    campos = {"quando": anotacao["quando"], "rede": "x", "conta": conta.ARROBA, "peca": anotacao.get("peca")}
    campos |= {"chave": anotacao["chave"], "id": anotacao["id"], "link": link(anotacao["id"])}
    campos["por"] = "mao" if anotacao["caminho"] == NA_MAO else "robo-x"
    return json.dumps(campos, ensure_ascii=False) + "\n"


def registrar(estado, pasta):
    try:
        escritos = {linha.get("id") for linha in ler(pasta) if linha.get("rede") == "x"}
    except ValueError:
        return f"não consegui ler o {ARQUIVO}: o que saiu ainda não foi anotado nele"
    novas = [_linha(r) for r in estado["registro"] if r["situacao"] == "saiu" and r["id"] not in escritos]
    if not novas:
        return ""
    antes = _texto(pasta)
    if antes and not antes.endswith("\n"):
        antes += "\n"
    guarda.trocar(pasta / ARQUIVO, antes + "".join(novas))
    return ""


def _escrever(pasta, conteudo):
    guarda.trocar(pasta / ARQUIVO, conteudo)


def anotar_na_mao(pasta, quando, chave, peca):
    antes = _texto(pasta)
    if antes and not antes.endswith("\n"):
        antes += "\n"
    campos = {"quando": quando, "rede": "x", "conta": conta.ARROBA, "peca": peca, "chave": chave}
    campos |= {"id": None, "link": None, "por": "mao"}
    _escrever(pasta, antes + json.dumps(campos, ensure_ascii=False) + "\n")


def completar(pasta, achados):
    linhas = ler(pasta)
    usados = {linha["id"] for linha in linhas if linha["rede"] == "x"}
    mudou = 0
    for linha in linhas:
        if linha["rede"] != "x" or linha["id"] is not None:
            continue
        for chave, numero, quando in achados:
            perto = abs(fila.momento(quando) - fila.momento(linha["quando"])) < UM_DIA
            if chave == linha["chave"] and perto and numero not in usados:
                linha["id"], linha["link"] = numero, link(numero)
                usados.add(numero)
                mudou += 1
                break
    if mudou:
        _escrever(pasta, "".join(json.dumps(linha, ensure_ascii=False) + "\n" for linha in linhas))
    return mudou
