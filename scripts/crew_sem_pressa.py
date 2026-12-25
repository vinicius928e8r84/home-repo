import re

Fail = None
crew = None

MARCA = "[sem pressa] "
CALMOS = {"merged", "main_verde"}
RECADO = re.compile(r"^\[time\] \S+(?: \([^)]*\))? avisa o chief: sem pressa: (.*)$", re.I | re.S)
PEDE = re.compile(
    r"\?|US\$|R\$|https?://|falh|err[oa]|quebr|bloque|trav|perd|parad|parei|caiu|cort|venc|urg|\bn[ãa]o\b|\bsem (?!pressa)|"
    r"precis|aprov|autoriz|libera|permi|decid|decis|escolh|confirm|respon|pergunt|d[úu]vida|posso|pode|devo|quer|"
    r"esper|aguard|gast|pag[ao]|public|merge|mescl|apag|dono", re.I)


def pode_esperar(item):
    if isinstance(item, str):
        recado = RECADO.match(item)
        return bool(recado) and not PEDE.search(recado.group(1))
    if item["kind"] == "fila_espera":
        return "disco" not in item["texto"].lower()
    return item["kind"] in CALMOS


def montar(itens, formatar):
    linhas = [item if isinstance(item, str) else formatar(item) for item in itens]
    if not itens or not all(pode_esperar(item) for item in itens):
        return "\n".join(linhas)
    return "\n".join([MARCA + "%d aviso%s, sem ação sua:" % (len(linhas), "s"[: len(linhas) > 1])] + linhas)
