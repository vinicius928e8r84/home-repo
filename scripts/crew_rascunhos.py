Fail = None
crew = None

LOTE = 3600
COM_TITULO = 6
PASSOU = {"pronta para merge": "com a revisão feita", "espera revisão": "só falta a revisão"}
CAIU = "espera conserto do CI"


def passou(pr, visto, nome):
    return pr["state"] == "OPEN" and pr.get("rascunho") in PASSOU and visto.get(nome) != pr["rascunho"]


def novos(repo, lista, visto):
    return [pr for pr in lista if passou(pr, visto, "%s#%d" % (repo, pr["number"]))]


def citar(pr, com_titulo):
    return "#%d «%s»" % (pr["number"], pr["title"]) if com_titulo else "#%d" % pr["number"]


def frase(lista):
    partes = []
    for estado, dito in PASSOU.items():
        prs = [pr for pr in lista if pr["rascunho"] == estado]
        if prs:
            partes.append("%s: %s" % (dito, ", ".join(citar(pr, len(lista) <= COM_TITULO) for pr in prs)))
    return "; ".join(partes)


def sem_os_que_cairam(visto, prs):
    caidos = {"%s#%d" % (repo, pr["number"]) for repo, lista in prs.items() for pr in lista if pr.get("rascunho") == CAIU or pr["state"] != "OPEN"}
    return {nome: estado for nome, estado in visto.items() if nome not in caidos}


def avisar(anterior, prs, lidos):
    antes = anterior.get("rascunhos", {})
    visto, agora = sem_os_que_cairam(antes.get("visto", {}), prs), crew.time.time()
    achados = {repo: novos(repo, prs[repo], visto) for repo in lidos}
    if agora - antes.get("t", 0) < LOTE or not any(achados.values()):
        return dict(antes, visto=visto)
    for repo, lista in achados.items():
        if lista:
            crew.emit("rascunhos_prontos", repo, repo=repo, quantos=len(lista), texto=frase(lista))
            visto.update({"%s#%d" % (repo, pr["number"]): pr["rascunho"] for pr in lista})
    return dict(t=agora, visto=visto)
