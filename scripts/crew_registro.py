import json
import os

Fail = None
crew = None


def acrescentar(caminho, entradas):
    linhas = "".join(json.dumps(entrada, ensure_ascii=False) + "\n" for entrada in entradas).encode("utf-8")
    if not linhas:
        return
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "a+b") as arquivo:
        if arquivo.seek(0, os.SEEK_END):
            arquivo.seek(-1, os.SEEK_END)
            linhas = linhas if arquivo.read(1) == b"\n" else b"\n" + linhas
        arquivo.write(linhas)


def ler_fila(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            tarefas = json.load(arquivo).get("tarefas", [])
    except FileNotFoundError:
        return []
    except (OSError, ValueError, AttributeError) as erro:
        raise Fail("fila", "_fila.json ilegível em %s: %s" % (caminho, erro)) from None
    if not isinstance(tarefas, list):
        raise Fail("fila", "_fila.json ilegível em %s: `tarefas` não é uma lista" % caminho)
    return tarefas


def abrir_fila():
    try:
        return crew.module("crew_fila").ler(), []
    except Fail as erro:
        return [], [dict(name="fila", caminho=crew.module("crew_fila").arquivo(), ilegivel=erro.error)]


def fila_ou_vazia():
    return abrir_fila()[0]


def fila_ilegivel():
    return abrir_fila()[1]


def saiu_da_fila(nome):
    tarefas, defeito = abrir_fila()
    return not defeito and nome not in {tarefa["name"] for tarefa in tarefas}
