import datetime
import glob
import json
import os
import re

REMENDO = 100000
LINHA = re.compile(r"(\d\d)/(\d\d) (\d\d:\d\d:\d\d) (.*)")
TAREFA = re.compile(r"tarefa ([a-z0-9-]+): (aberta|pronta|falhou)(.*)")
LIMITE = re.compile(r"(pod-\d+): limite sobe para (\d+) agentes")
PRONTOS = re.compile(r"prontos em (\d+) s: (.*)")
POD = re.compile(r"(pod-\d+) (instalado|apagado)")


def ler_pesado(pasta):
    lidas = [(arquivo, json.loads(linha)) for arquivo in sorted(glob.glob(os.path.join(pasta, "pesado-*.jsonl"))) for linha in linhas_de(arquivo)]
    boas = [corrida(arquivo, dado) for arquivo, dado in lidas if dado["espera_s"] < REMENDO]
    return boas, len(lidas) - len(boas)


def linhas_de(arquivo):
    with open(arquivo, encoding="utf-8") as f:
        return f.read().splitlines()


def corrida(arquivo, dado):
    fim = datetime.datetime.fromisoformat(dado["at"]).timestamp()
    comeco = fim - dado["duracao_s"]
    return dict(maquina=os.path.basename(arquivo)[len("pesado-"):-len(".jsonl")], agente=dado["worker"], pediu=comeco - dado["espera_s"],
                comeco=comeco, fim=fim, dono=dado["prioridade"] == "dono")


def ler_eventos(arquivo, ano, fuso_horas):
    fuso, eventos = datetime.timezone(datetime.timedelta(hours=fuso_horas)), []
    with open(arquivo, encoding="utf-8") as f:
        for linha in f:
            achada = LINHA.match(linha)
            if not achada:
                continue
            dia, mes, hora, texto = achada.groups()
            quando = datetime.datetime.fromisoformat("%d-%s-%sT%s" % (ano, mes, dia, hora)).replace(tzinfo=fuso).timestamp()
            eventos.append(dict(quando=quando, **classificar(texto)))
    return eventos


def classificar(texto):
    if achada := TAREFA.match(texto):
        nome, estado, resto = achada.groups()
        return dict(tipo=estado, tarefa=nome, desistiu=estado == "falhou" and not resto.startswith(":"))
    if achada := LIMITE.match(texto):
        return dict(tipo="limite", maquina=achada[1], vagas=int(achada[2]))
    if achada := PRONTOS.match(texto):
        return dict(tipo="pedido", demorou=int(achada[1]), maquinas=achada[2].split(", "))
    if achada := POD.match(texto):
        return dict(tipo=achada[2], maquina=achada[1])
    return dict(tipo="outro")
