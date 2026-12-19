import json
import os
from dataclasses import dataclass

OK, AVISO, FALHOU = "ok", "aviso", "falhou"
ROTULOS = {OK: "ok     ", AVISO: "aviso  ", FALHOU: "FALHOU "}
CAMINHO_DOS_LIMITES = os.path.join(os.path.dirname(__file__), "limites.json")


def carregar_limites(caminho=CAMINHO_DOS_LIMITES):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


LIMITES = carregar_limites()


class ErroDaGravacao(Exception):
    pass


@dataclass(frozen=True)
class Achado:
    nome: str
    estado: str
    detalhe: str
    conserto: str = ""
    segundos: float = 0.0


def certo(nome, detalhe):
    return Achado(nome, OK, detalhe)


def errado(nome, detalhe, conserto):
    return Achado(nome, FALHOU, detalhe, conserto)


def aviso(nome, detalhe, conserto=""):
    return Achado(nome, AVISO, detalhe, conserto)


def passou(achados):
    return all(a.estado != FALHOU for a in achados)


def linhas(achados):
    saida = []
    for a in achados:
        tempo = f" ({a.segundos:g} s)" if a.segundos >= 1 else ""
        saida.append(f"{ROTULOS[a.estado]}{a.nome}: {a.detalhe}{tempo}")
        if a.conserto:
            saida.append(f"        conserto: {a.conserto}")
    return saida


def veredito(achados):
    falhas = [a.nome for a in achados if a.estado == FALHOU]
    if falhas:
        return f"REPROVADO: {len(falhas)} de {len(achados)} checagens falharam ({', '.join(falhas)})"
    return f"APROVADO: {len(achados)} checagens passaram"


def checagem_do_registro(achados):
    return {a.nome: a.estado == OK for a in achados}
