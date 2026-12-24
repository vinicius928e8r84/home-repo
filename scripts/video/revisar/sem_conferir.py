import json
import time
from pathlib import Path

PRAZO_H = 4
DE_OUTRA_RODADA = "conferir-experimentais.json"


def ler(caminho):
    try:
        pedido = json.loads(caminho.read_text(encoding="utf-8"))
        return pedido if Path(pedido["pasta"]) == caminho.parent else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def conferido(pasta, video):
    achados = [*pasta.glob("conferir.json"), *(video.parent / "trabalho" / video.stem).glob("conferir*.json")]
    feito = video.stat().st_mtime
    return any(c.name != DE_OUTRA_RODADA and c.stat().st_mtime >= feito for c in achados)


def atrasado(caminho, agora):
    pedido = ler(caminho)
    if pedido is None:
        return None
    try:
        video = Path(pedido["video"])
        horas = (agora - caminho.stat().st_mtime) / 3600
        return (video, int(horas)) if horas >= PRAZO_H and not conferido(caminho.parent, video) else None
    except (OSError, KeyError, TypeError):
        return None


def atrasados(raiz, agora=None):
    agora = time.time() if agora is None else agora
    achados = (atrasado(c, agora) for c in sorted(Path(raiz).glob("trabalho/*/depois/pedido.json")))
    return [a for a in achados if a]
