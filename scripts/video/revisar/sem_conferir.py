import os
import json
import shlex
import time
from pathlib import Path

PRAZO_H = 4
PYTHON = os.path.expanduser("~/video-venv/bin/python")
DE_OUTRA_RODADA = "conferir-experimentais.json"


def conferido(pasta, video, feito):
    achados = [*pasta.glob("conferir.json"), *(video.parent / "trabalho" / video.stem).glob("conferir*.json")]
    return any(c.name != DE_OUTRA_RODADA and c.stat().st_mtime >= feito for c in achados)


def comando(pedido):
    conferir = [PYTHON, "-m", "scripts.video", "conferir", pedido["video"], "--parte", pedido["parte"],
                "--raiz", pedido["raiz"], "--saida", f"{pedido['pasta']}/conferir.json"]
    return f"cd {shlex.quote(pedido['repo'])} && python3 scripts/crew.py pesado -- {shlex.join(conferir)}"


def atrasado(caminho, agora):
    pedido = json.loads(caminho.read_text(encoding="utf-8"))
    if Path(pedido["pasta"]) != caminho.parent:
        return None
    pedido["video"].encode("utf-8")
    video = Path(pedido["video"])
    feito = video.stat().st_mtime
    horas = (agora - feito) / 3600
    if horas < PRAZO_H or conferido(caminho.parent, video, feito):
        return None
    return {"video": video, "feito": int(feito), "horas": int(horas), "comando": comando(pedido)}


def atrasados(raiz, agora=None):
    agora = time.time() if agora is None else agora
    achados, erros = [], []
    for caminho in sorted(Path(raiz).glob("trabalho/*/depois/pedido.json")):
        try:
            achados.append(atrasado(caminho, agora))
        except FileNotFoundError:
            continue
        except Exception as erro:
            erros.append(f"{caminho}: {type(erro).__name__}: {erro}")
    return [a for a in achados if a], erros
