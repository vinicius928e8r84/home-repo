import concurrent.futures
import json
import os
import re
import subprocess

Fail = None
crew = None

INTERVALO = 600
ROTULOS = (("wayfinder:map", "mapa"), ("frente", "frente"))
DE_RODADA = ("wayfinder:grilling", "wayfinder:prototype")
GITHUB = re.compile(r"github\.com[/:]([^/\s]+/[^/\s]+?)(?:\.git)?/?$")
ALVO = re.compile(r"^(?:(?:https?://)?github\.com/([^/\s]+/[^/\s]+)/issues/|(?:([^#\s]+)#)?#?)(\d+)$")


def arquivo():
    return os.path.join(crew.STATE, "_frentes.json")


def slug_de(repo):
    achado = GITHUB.search(str(repo.get("remote") or "").strip())
    return achado.group(1) if achado else None


def ler_pedacos(texto):
    decodificador, itens, i = json.JSONDecoder(), [], 0
    while i < len(texto):
        if texto[i].isspace():
            i += 1
            continue
        pedaco, i = decodificador.raw_decode(texto, i)
        itens += pedaco if isinstance(pedaco, list) else [pedaco]
    return itens


def gh_api(caminho):
    try:
        saida = subprocess.run(["gh", "api", "--paginate", caminho], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("gh", str(e)) from e
    if saida.returncode != 0:
        raise Fail("gh", (saida.stderr or saida.stdout).strip() or "exit %d" % saida.returncode)
    return ler_pedacos(saida.stdout)


def issues(slug, filtro):
    return [i for i in gh_api("repos/%s/issues?%s&per_page=100" % (slug, filtro)) if "pull_request" not in i]


def filha(item, pai):
    return dict(numero=item["number"], titulo=item.get("title", ""), aberta=item.get("state") == "open", de=pai,
                bloqueada=bool((item.get("issue_dependencies_summary") or {}).get("blocked_by")), pega=bool(item.get("assignees")),
                rotulos=[r.get("name") for r in item.get("labels") or []])


def filhas_de(slug, numero):
    return [filha(i, numero) for i in gh_api("repos/%s/issues/%d/sub_issues?per_page=100" % (slug, numero))]


def primeira_linha(texto):
    return next((linha for linha in (texto or "").splitlines() if linha.strip()), "")


def liga_a(item, slug, numero):
    padrao = r"\bmapa\s*\[[^\]]*\]\(https?://github\.com/%s/issues/%d\)" % (re.escape(slug), numero)
    return re.search(padrao, primeira_linha(item.get("body")), re.I) is not None


def continuacoes(slug, frente, abertas, numeros):
    return [dict(numero=i["number"], titulo=i.get("title", ""), corpo=i.get("body")) for i in abertas if i["number"] not in numeros and liga_a(i, slug, frente["numero"])]


def frentes_do_repo(nome, slug):
    achadas = {}
    for rotulo, tipo in ROTULOS:
        for item in issues(slug, "state=all&labels=" + rotulo):
            achadas.setdefault(item["number"], dict(repo=nome, numero=item["number"], titulo=item.get("title", ""), tipo=tipo,
                                                    aberta=item.get("state") == "open", url=item.get("html_url", ""), corpo=item.get("body")))
    abertas = issues(slug, "state=open")
    for frente in achadas.values():
        frente["continuacoes"] = continuacoes(slug, frente, abertas, achadas)
        frente["campos"] = crew.module("crew_frente_campos").ler(frente.pop("corpo"), *[c.pop("corpo") for c in frente["continuacoes"]])
        frente["filhas"] = []
        if frente["aberta"] or frente["continuacoes"]:
            for numero in [frente["numero"]] + [c["numero"] for c in frente["continuacoes"]]:
                frente["filhas"] += filhas_de(slug, numero)
    return sorted(achadas.values(), key=lambda f: f["numero"])


def ler_um(nome, slug):
    try:
        return frentes_do_repo(nome, slug), None
    except (Fail, ValueError, KeyError) as e:
        return None, str(getattr(e, "error", e))


def ler_repos(anterior):
    slugs = {nome: slug_de(repo) for nome, repo in crew.load("repos.json").items() if slug_de(repo)}
    frentes, erros = {}, {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(slugs))) as fila:
        lidos = {nome: fila.submit(ler_um, nome, slug) for nome, slug in slugs.items()}
    for nome in sorted(lidos):
        achadas, erro = lidos[nome].result()
        if erro:
            erros[nome] = erro
        frentes[nome] = anterior.get("frentes", {}).get(nome, []) if erro else achadas
    return frentes, erros


def refresh(agora=False):
    anterior = crew.file_state(arquivo())
    if not agora and crew.time.time() - anterior.get("t", 0) < INTERVALO:
        return
    frentes, erros = ler_repos(anterior)
    if not frentes and not erros:
        return
    os.makedirs(crew.STATE, exist_ok=True)
    crew.write_text(arquivo(), json.dumps(dict(t=crew.time.time(), at=crew.now(), frentes=frentes, erros=erros), ensure_ascii=False))


def lidas():
    return crew.file_state(arquivo())


def repo_de(texto):
    repos = crew.load("repos.json")
    for nome, repo in repos.items():
        if texto in (nome, repo.get("short")) or (slug_de(repo) or "").casefold() == texto.casefold():
            return nome
    return None


def alvo(texto, repo_padrao=None):
    achado = ALVO.match(str(texto or "").strip())
    if not achado:
        return None
    nome = achado.group(1) or achado.group(2)
    return (repo_de(nome) or nome if nome else repo_padrao), int(achado.group(3))


def numeros(frente):
    return [frente["numero"]] + [c["numero"] for c in frente.get("continuacoes", [])]


def e_dela(frente, repo_e_numero):
    if not repo_e_numero:
        return False
    repo, numero = repo_e_numero
    return repo in (None, frente["repo"]) and numero in numeros(frente)


def todas():
    return [f for lista in lidas().get("frentes", {}).values() for f in lista]


def da_tarefa(frentes, tarefa):
    destino = alvo(tarefa.get("frente"), tarefa.get("repo"))
    return next((f for f in frentes if e_dela(f, destino)), None)
