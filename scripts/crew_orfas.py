import json
import os
import subprocess

Fail = None
crew = None

CODIGO_SEM_PR_MIN = 30
ORFA_AVISO_MIN = 120


def arquivo():
    return os.path.join(crew.STATE, "orfas.json")


def tem_pr_na_branch(meta):
    caminho = crew.module("crew_prs").clone_local(meta)
    if not caminho:
        return True
    try:
        saida = subprocess.run(["gh", "pr", "list", "--head", meta["branch"], "--state", "all", "--limit", "1", "--json", "number"], cwd=caminho,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False)
        return saida.returncode != 0 or bool(json.loads(saida.stdout))
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return True


def commit_mais_antigo(meta):
    try:
        saida = subprocess.run(crew.git_argv(meta) + ["log", meta["base"] + ".." + meta["branch"], "--format=%ct"], capture_output=True,
                               text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    tempos = [int(t) for t in saida.stdout.split() if t.isdigit()] if saida.returncode == 0 else []
    return min(tempos) if tempos else None


def codigo_sem_pr(meta, agora):
    if meta.get("host") or not meta.get("base") or not meta.get("branch") or crew.module("crew_vigia").pediu_sem_pr(meta):
        return False
    if any(e and e["kind"] == "report_written" and e["worker"] == meta["name"] for e in crew.read_events()):
        return False
    primeiro = commit_mais_antigo(meta)
    if primeiro is None or agora - primeiro < CODIGO_SEM_PR_MIN * 60:
        return False
    return crew.snapshot(meta, False)["state"] != "working" and not tem_pr_na_branch(meta)


def orfas():
    prs = crew.file_state(os.path.join(crew.STATE, "prs.json")).get("prs", {})
    vivos = {(m["repo"], m["branch"]) for m in crew.workers()}
    todos = {(m["repo"], m["branch"]) for m in crew.workers(True)}
    return [dict(pr, repo=repo) for repo, lista in prs.items() for pr in lista
            if pr["state"] == "OPEN" and (repo, pr["branch"]) in todos and (repo, pr["branch"]) not in vivos]


def rodada():
    agora = crew.time.time()
    dados = crew.file_state(arquivo())
    avisados, desde = set(dados.get("codigo_sem_pr", [])), dados.get("orfas", {})
    for meta in crew.workers():
        if meta["name"] not in avisados and codigo_sem_pr(meta, agora):
            crew.emit("codigo_sem_pr", meta["name"])
            avisados.add(meta["name"])
    novas = {}
    for pr in orfas():
        chave = f"{pr['repo']}#{pr['number']}"
        antes = desde.get(chave, dict(t=agora, avisada=False))
        if not antes["avisada"] and agora - antes["t"] >= ORFA_AVISO_MIN * 60:
            crew.emit("pr_orfa", "PR #%d" % pr["number"], repo=pr["repo"], number=pr["number"], head=pr["head"], title=pr["title"], estado=pr["estado"])
            antes["avisada"] = True
        novas[chave] = antes
    crew.write_text(arquivo(), json.dumps(dict(codigo_sem_pr=sorted(avisados), orfas=novas)))


def linhas():
    achadas = orfas()
    if not achadas:
        return []
    return ["## PR órfã (%d)" % len(achadas)] + ["- **%s#%d** «%s»: sem worker vivo; último veredito: %s" % (p["repo"], p["number"], p["title"], p["estado"])
                                               for p in achadas] + [""]
