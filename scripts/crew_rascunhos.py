import json
import os
import re

Fail = None
crew = None

LOTE = 3600
COM_TITULO = 6
SO_REVISAO = "só falta a revisão"
FALAS = ("com a revisão feita", "já revisada, com achados a consertar", "já revisada com CLEAN, mas o registro não vale neste head", SO_REVISAO)
PASSOU = ("pronta para merge", "espera revisão")
QUEM_REGISTRA = ("OWNER", "MEMBER", "COLLABORATOR")
VEREDITO = re.compile(r"^\W*veredito:[ \t*_`]*([^\n*_`]+)", re.I | re.M)
ALVO = re.compile(r"([^#]+)(?:#\d+)?")


def arquivo():
    return os.path.join(crew.STATE, "segurados.json")


def nome_de(repo, pr):
    return "%s#%d" % (repo, pr["number"])


def novos(repo, lista, visto, segurados):
    if repo in segurados:
        return []
    return [pr for pr in lista if pr["state"] == "OPEN" and pr.get("rascunho") in PASSOU and nome_de(repo, pr) not in visto | set(segurados)]


def registros(caminho):
    lidas = crew.module("crew_prs").gh_json(caminho, "pr", "list", "--state", "open", "--draft", "--limit", "300", "--json", "number,comments,reviews")
    achados = {}
    for pr in lidas:
        itens = [(item.get("submittedAt") or item.get("createdAt") or "", item.get("body") or "") for item in (pr.get("comments") or []) + (pr.get("reviews") or [])
                 if item.get("authorAssociation") in QUEM_REGISTRA]
        achados[pr["number"]] = [corpo for _, corpo in sorted(itens)]
    return achados


def fala(pr, textos):
    if pr["rascunho"] == "pronta para merge":
        return FALAS[0]
    vereditos = [achado.group(1).strip() for achado in map(VEREDITO.search, textos) if achado]
    if not vereditos:
        return SO_REVISAO
    return FALAS[2] if vereditos[-1].upper() == "CLEAN" else FALAS[1]


def citar(pr, com_titulo):
    citada = "#%d «%s»" % (pr["number"], pr["title"]) if com_titulo else "#%d" % pr["number"]
    return "%s (%s)" % (citada, crew.module("crew_prs").FALTA_E2E) if pr.get("falta_e2e") else citada


def frase(lista, lidos):
    grupos = {dito: [] for dito in FALAS}
    for pr in lista:
        grupos[fala(pr, lidos.get(pr["number"], []))].append(citar(pr, len(lista) <= COM_TITULO))
    return "; ".join("%s: %s" % (dito, ", ".join(prs)) for dito, prs in grupos.items() if prs)


def abertos(visto, prs):
    fechados = {nome_de(repo, pr) for repo, lista in prs.items() for pr in lista if pr["state"] != "OPEN"}
    return set(visto) - fechados


def dizer(repo, caminho, lista):
    try:
        texto = frase(lista, registros(caminho))
    except (Fail, ValueError, KeyError):
        return set()
    crew.emit("rascunhos_prontos", repo, repo=repo, quantos=len(lista), texto=texto)
    return {nome_de(repo, pr) for pr in lista}


def avisar(anterior, prs, lidos):
    antes = anterior.get("rascunhos", {})
    visto, agora = abertos(antes.get("visto", []), prs), crew.time.time()
    if agora - antes.get("t", 0) < LOTE:
        return dict(antes, visto=sorted(visto))
    segurados, caminhos = crew.file_state(arquivo()), crew.module("crew_prs").repos_abertos()
    ditos = set()
    for repo in lidos:
        lista = novos(repo, prs[repo], visto, segurados)
        if lista and repo in caminhos:
            ditos |= dizer(repo, caminhos[repo], lista)
    return dict(t=agora if ditos else antes.get("t", 0), visto=sorted(visto | ditos))


def conferir(alvo, motivo, segurados, soltar):
    partes = ALVO.fullmatch(alvo)
    if not partes or partes.group(1) not in crew.load("repos.json"):
        raise Fail("segurar", "%r não é REPO nem REPO#N de repos.json" % alvo)
    if soltar and alvo not in segurados:
        raise Fail("segurar", "%s não está segurado" % alvo)
    if not soltar and not (motivo or "").strip():
        raise Fail("segurar", "diga o motivo: segurar %s 'por quê'" % alvo)


def comando(a):
    segurados = crew.file_state(arquivo())
    if a.alvo:
        conferir(a.alvo, a.motivo, segurados, a.soltar)
        segurados.pop(a.alvo, None)
        if not a.soltar:
            segurados[a.alvo] = dict(motivo=a.motivo.strip(), desde=crew.now())
        crew.write_text(arquivo(), json.dumps(segurados, ensure_ascii=False))
    return dict(ok=True, segurados=segurados)


def registrar(sub):
    s = sub.add_parser("segurar", help="drafts held on purpose: `segurar REPO#N 'why'` or `segurar REPO 'why'` keeps them out of the notice of drafts whose checks went green; --soltar releases; with no target, lists what is held")
    s.add_argument("alvo", nargs="?", help="REPO#N for one draft, REPO for every draft of a paused repo")
    s.add_argument("motivo", nargs="?")
    s.add_argument("--soltar", action="store_true", help="release it: what went green meanwhile enters the next notice")
    s.set_defaults(fn=comando)
