import re

Fail = None
crew = None

MARCA = "[rotina] "
TIPOS = {"merged", "main_verde", "handoff", "pr_ready_review"}
RECADOS = re.compile(r"\[time\] recados\b[^\n]*: acabou, deu certo\. Log: (\S+)")
FALHA = re.compile(r'"(?:ok|delivered)": false|Traceback|"error"')


def sem_falha(log):
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            return not FALHA.search(f.read())
    except OSError:
        return False


def pode_esperar(item):
    if isinstance(item, str):
        recados = RECADOS.fullmatch(item)
        return bool(recados) and sem_falha(recados.group(1))
    return item["kind"] in TIPOS and not item.get("lembrete") and not item.get("com_pedido")


def montar(itens, formatar):
    agora, rotina = [], []
    for item in itens:
        (rotina if pode_esperar(item) else agora).append(item if isinstance(item, str) else formatar(item))
    cabeca = [MARCA + "%d aviso%s em lote, sem pedido nem falha:" % (len(rotina), "s"[: len(rotina) > 1])] if rotina else []
    return "\n".join(agora + cabeca + rotina)
