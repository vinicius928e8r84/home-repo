import json
import os
import re
import subprocess
from urllib.parse import urlsplit

Fail = None
crew = None

INTERVALO = 120
ABERTAS = "300"
RECENTES = "60"
CAMPOS = "number,headRefName,headRefOid,isDraft,state,title,statusCheckRollup"
REGISTRO = "Registro da PR"
SEM_FALHA = {"SUCCESS", "NEUTRAL", "SKIPPED"}
CONTEXTO_PENDENTE = {"PENDING", "EXPECTED"}
TESTES_OK = "Testes ok"
E2E_PULADO = re.compile(r"e2e \(\$\{\{.*\}\}/\d+\)")
E2E_EXIGIDO = re.compile(r"e2e \(\d+/\d+\)")
FALTA_E2E = "falta o e2e, roda ao sair do rascunho"
SEM_INICIO = "0001-01-01"
NA_FILA = "9999"
AVISAM = {"espera revisão": "pr_ready_review", "pronta para merge": "pr_ready_merge"}


def arquivo():
    return os.path.join(crew.STATE, "prs.json")


def veredito_do_check(check):
    if check.get("__typename") == "StatusContext":
        bruto = check.get("state", "")
        return "rodando" if bruto in CONTEXTO_PENDENTE else "ok" if bruto == "SUCCESS" else "falhou"
    if check.get("status") != "COMPLETED":
        return "rodando"
    return "ok" if check.get("conclusion") in SEM_FALHA else "falhou"


def decidir(checks):
    vereditos = [v for _, v in checks]
    outros = [v for nome, v in checks if nome != REGISTRO]
    registro = [v for nome, v in checks if nome == REGISTRO]
    if "rodando" in vereditos:
        return "espera CI"
    if "falhou" in outros:
        return "espera conserto do CI"
    if not registro or "falhou" in registro:
        return "espera revisão"
    return "pronta para merge"


def nome_do_check(check):
    return check.get("name") or check.get("context") or ""


def inicio(check):
    quando = check.get("startedAt") or ""
    sem_inicio = not quando or quando.startswith(SEM_INICIO)
    return NA_FILA if sem_inicio and veredito_do_check(check) == "rodando" else quando


def origem(check):
    if nome_do_check(check) == REGISTRO:
        return REGISTRO, "", ""
    link = check.get("detailsUrl") or check.get("targetUrl") or ""
    return nome_do_check(check), check.get("workflowName") or "", urlsplit(link).netloc


def mais_novos(rollup):
    ultimo = {}
    for c in rollup:
        ultimo[origem(c)] = max(ultimo.get(origem(c), ""), inicio(c))
    return [c for c in rollup if inicio(c) == ultimo[origem(c)]]


def execucao(check):
    achada = re.search(r"/runs/(\d+)", check.get("detailsUrl") or "")
    return achada.group(1) if achada else None


def so_falta_o_e2e(pr):
    checks = mais_novos(pr.get("statusCheckRollup") or [])
    vermelhos = [c for c in checks if nome_do_check(c) != REGISTRO and veredito_do_check(c) == "falhou"]
    if not pr.get("isDraft") or [(nome_do_check(c), c.get("conclusion")) for c in vermelhos] != [(TESTES_OK, "FAILURE")]:
        return False
    da_rodada = [c for c in checks if execucao(c) and execucao(c) == execucao(vermelhos[0])]
    pulados = [nome_do_check(c) for c in da_rodada if c.get("conclusion") in ("SKIPPED", "NEUTRAL")]
    return len(pulados) == 1 and bool(E2E_PULADO.fullmatch(pulados[0]))


def pelos_checks(checks):
    return decidir([(nome_do_check(c), veredito_do_check(c)) for c in checks]) if checks else "espera CI"


def estado(pr):
    if pr["state"] != "OPEN":
        return "mesclada" if pr["state"] == "MERGED" else "fechada"
    return "espera CI" if pr.get("isDraft") else pelos_checks(mais_novos(pr.get("statusCheckRollup") or []))


def do_rascunho(pr):
    if not pr.get("isDraft"):
        return None
    checks = mais_novos(pr.get("statusCheckRollup") or [])
    return pelos_checks([c for c in checks if nome_do_check(c) != TESTES_OK] if so_falta_o_e2e(pr) else checks)


def resumir_pr(pr):
    return dict(number=pr["number"], branch=pr["headRefName"], head=pr["headRefOid"], title=pr.get("title", ""),
                state=pr["state"], estado=estado(pr), rascunho=do_rascunho(pr), falta_e2e=so_falta_o_e2e(pr), freios=any(c.get("name") == "Freios" and c.get("conclusion") == "SUCCESS"
                                                              for c in pr.get("statusCheckRollup") or []))


def buscar(repo_path):
    vistas = {}
    for estado_pedido, limite in (("open", ABERTAS), ("all", RECENTES)):
        for pr in listar(repo_path, estado_pedido, limite):
            vistas.setdefault(pr["number"], pr)
    return list(vistas.values())


def listar(repo_path, estado_pedido, limite):
    return gh_json(repo_path, "pr", "list", "--state", estado_pedido, "--limit", limite, "--json", CAMPOS)


def gh_json(repo_path, *args):
    try:
        saida = subprocess.run(["gh", *args], cwd=repo_path,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("gh", str(e)) from e
    if saida.returncode != 0:
        raise Fail("gh", (saida.stderr or saida.stdout).strip() or "exit %d" % saida.returncode)
    return json.loads(saida.stdout)


def viva(repo, numero):
    caminho = os.path.expanduser(crew.load("repos.json").get(repo, {}).get("path", ""))
    if not caminho or not numero or not os.path.isdir(caminho):
        return None
    try:
        saida = subprocess.run(["gh", "pr", "view", str(numero), "--json", "state,headRefOid"], cwd=caminho, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=30, check=False)
        dados = json.loads(saida.stdout) if saida.returncode == 0 else {}
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return dict(state=dados["state"], head=dados["headRefOid"]) if "state" in dados and "headRefOid" in dados else None


def repos_abertos():
    abertos = {}
    for m in crew.workers(True):
        caminho = clone_local(m)
        if caminho:
            abertos[m["repo"]] = caminho
    return abertos


def clone_local(meta):
    if os.path.isdir(meta.get("repo_path", "")):
        return meta["repo_path"]
    caminho = os.path.expanduser(crew.load("repos.json").get(meta["repo"], {}).get("path", ""))
    return caminho if caminho and os.path.isdir(caminho) else None


def ler_repos(anterior):
    prs, erros = {}, {}
    for repo, caminho in repos_abertos().items():
        try:
            prs[repo] = [resumir_pr(p) for p in buscar(caminho)]
        except (Fail, ValueError, KeyError) as e:
            erros[repo] = str(getattr(e, "error", e))
            prs[repo] = anterior.get("prs", {}).get(repo, [])
    return prs, erros


def chave(repo, pr):
    return "%s#%d" % (repo, pr["number"])


def marca(pr):
    return "%s:%s" % (pr["head"], pr["estado"])


def novidades(anterior, prs):
    visto = anterior.get("visto", {})
    achados = []
    for repo in anterior.get("lidos", []):
        for pr in prs.get(repo, []):
            if pr["state"] == "OPEN" and pr["estado"] in AVISAM and visto.get(chave(repo, pr)) != marca(pr):
                achados.append((repo, pr))
    return achados


def lembrar(anterior, prs):
    visto = dict(anterior.get("visto", {}))
    for repo, lista in prs.items():
        for pr in lista:
            if pr["state"] == "OPEN" and pr["estado"] in AVISAM:
                visto[chave(repo, pr)] = marca(pr)
    return visto


def autores():
    return {(m["repo"], m["branch"]): m["name"] for m in crew.workers(True)}


def revisando():
    return {(m["repo"], m.get("done_when", "")) for m in crew.workers() if m.get("type") == "review"}


def tem_revisor(revisores, repo, numero):
    marca_pr = "#%d " % numero
    return any(r == repo and marca_pr in feito + " " for r, feito in revisores)


def avisar(achados):
    nomes, revisores = autores(), revisando()
    for repo, pr in achados:
        if pr["estado"] == "espera revisão" and not pr.get("conserto") and tem_revisor(revisores, repo, pr["number"]):
            continue
        quem = nomes.get((repo, pr["branch"]), "PR #%d" % pr["number"])
        crew.emit(AVISAM[pr["estado"]], quem, repo=repo, number=pr["number"], head=pr["head"], title=pr["title"])


def refresh():
    anterior = crew.file_state(arquivo())
    if crew.time.time() - anterior.get("t", 0) < INTERVALO:
        return
    prs, erros = ler_repos(anterior)
    lidos = [repo for repo in prs if repo not in erros]
    automaticas = crew.module("crew_revisor_auto").abrir(prs, lidos, anterior)
    if automaticas is None:
        return
    if anterior:
        avisar((repo, pr) for repo, pr in novidades(anterior, prs) if chave(repo, pr) not in automaticas)
    rascunhos = crew.module("crew_rascunhos").avisar(anterior, prs, lidos)
    dados = dict(t=crew.time.time(), at=crew.now(), prs=prs, visto=lembrar(anterior, prs), lidos=lidos, erros=erros, rascunhos=rascunhos)
    crew.write_text(arquivo(), json.dumps(dados, ensure_ascii=False))


def leitura_falhou(repo):
    return repo in crew.file_state(arquivo()).get("erros", {})


def com_pr():
    dados = crew.file_state(arquivo())
    prs, erros = dados.get("prs", {}), dados.get("erros", {})
    return {m["name"] for m in crew.workers(True)
            if m["repo"] in erros or any(p["branch"] == m["branch"] for p in prs.get(m["repo"], []))}
