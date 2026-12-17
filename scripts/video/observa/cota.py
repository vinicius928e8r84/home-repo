from datetime import datetime, timedelta, timezone

from scripts.video.observa.sessoes import ler_json

SEMANA = timedelta(days=7)
PROVEDOR = "claude-bridge/"


def instante_utc(texto):
    try:
        momento = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None
    return momento if momento.tzinfo else momento.replace(tzinfo=timezone.utc)


def janela_semanal(caminho):
    janela = (ler_json(caminho).get("janelas") or {}).get("7d") or {}
    usado, reset = janela.get("usado"), instante_utc(janela.get("reset"))
    if isinstance(usado, bool) or not isinstance(usado, (int, float)) or reset is None:
        return None
    return {"usado": usado, "inicio": reset - SEMANA, "reset": reset}


def peso(sessao):
    return sessao["custo"]["usd"] or 0.0


def na_janela(sessao, janela):
    fim = instante_utc(sessao.get("fim"))
    return bool(fim) and fim >= janela["inicio"] and str(sessao.get("modelo") or "").startswith(PROVEDOR)


def repartir(sessoes, todas, janela):
    if janela is None:
        return {}
    total = sum(peso(s) for s in todas if na_janela(s, janela))
    if total <= 0:
        return {}
    return {id(s): round(janela["usado"] * peso(s) / total, 3) for s in sessoes if na_janela(s, janela)}
