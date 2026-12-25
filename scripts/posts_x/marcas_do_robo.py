import json
from datetime import datetime, timedelta

ESTADO = "robo-pc.json"
TOLERANCIA = timedelta(minutes=20)
PENDENTES = ("marcado", "esperando", "chamando")


def ler(pasta):
    arquivo = pasta / ESTADO
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def vencida(ficha, agora):
    return agora > datetime.fromisoformat(ficha["quando"]) + TOLERANCIA


def pendentes(pasta):
    agora = datetime.now().astimezone()
    horas = {n: f for n, f in ler(pasta).items() if f["fase"] in PENDENTES and f.get("quando")}
    return {n: f for n, f in horas.items() if f["fase"] == "chamando" or not vencida(f, agora)}


def marcadas(pasta):
    agora = datetime.now().astimezone()
    return {n: f for n, f in ler(pasta).items() if f["fase"] == "marcado" and not vencida(f, agora)}
