import json
from datetime import datetime, timedelta

ESTADO = "robo-pc.json"
TOLERANCIA = timedelta(minutes=20)


def ler(pasta):
    arquivo = pasta / ESTADO
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def vencida(ficha, agora):
    return agora > datetime.fromisoformat(ficha["quando"]) + TOLERANCIA


def marcadas(pasta):
    agora = datetime.now().astimezone()
    return {n: f for n, f in ler(pasta).items() if f["fase"] == "marcado" and not vencida(f, agora)}
