import json
from datetime import datetime, timedelta

from scripts.coletor import guarda
from scripts.posts_x import fila

ARQUIVO = "batida.json"
RODADA_INTEIRA = timedelta(minutes=4, seconds=30)


def _ultima(pasta):
    try:
        return datetime.fromisoformat(json.loads((pasta / ARQUIVO).read_text(encoding="utf-8"))["quando"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _passou_a_valer(post, zona):
    return max(fila.momento(post[campo], zona) for campo in ("quando", "aprovado_em") if post.get(campo))


def _chegou_a_hora(pasta, ultima, agora):
    try:
        zona = fila.fuso(pasta)
        aprovados = [post for post in fila.ler(pasta)["posts"] if post["estado"] == "aprovado"]
        return any(ultima < _passou_a_valer(post, zona) <= agora for post in aprovados)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def e_hora(pasta, agora=None):
    agora = agora or datetime.now().astimezone()
    ultima = _ultima(pasta)
    recente = ultima is not None and timedelta(0) <= agora - ultima < RODADA_INTEIRA
    if recente and not _chegou_a_hora(pasta, ultima, agora):
        return False
    guarda.trocar(pasta / ARQUIVO, json.dumps({"quando": agora.isoformat()}))
    return True
