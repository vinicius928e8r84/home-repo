import json
import re

Fail = None
crew = None

MARCA = "[rotina] "
TIPOS = {"merged", "closed", "main_verde", "handoff", "pr_ready_review", "rascunhos_prontos"}
RECADOS = re.compile(r"\[time\] recados\b[^\n]*: acabou, deu certo\. Log: (\S+)")


def deu_certo(resposta):
    return isinstance(resposta, dict) and resposta.get("ok") is True and resposta.get("delivered") is not False and "error" not in resposta


def sem_falha(log):
    try:
        with open(log, encoding="utf-8") as f:
            resto = f.read().strip()
        respostas = []
        while resto:
            resposta, fim = json.JSONDecoder().raw_decode(resto)
            respostas.append(resposta)
            resto = resto[fim:].lstrip()
    except (OSError, ValueError):
        return False
    return bool(respostas) and all(map(deu_certo, respostas))


def pode_esperar(item):
    if isinstance(item, str):
        recados = RECADOS.fullmatch(item)
        return bool(recados) and sem_falha(recados.group(1))
    return item["kind"] in TIPOS and not any(item.get(motivo) for motivo in ("lembrete", "com_pedido", "acorda"))


def montar(itens, formatar):
    agora, rotina = [], []
    for item in itens:
        (rotina if pode_esperar(item) else agora).append(item if isinstance(item, str) else formatar(item))
    cabeca = [MARCA + "%d aviso%s em lote, sem pedido nem falha:" % (len(rotina), "s"[: len(rotina) > 1])] if rotina else []
    return "\n".join(agora + cabeca + rotina)
