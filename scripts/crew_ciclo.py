import datetime
import json
import math
import os
import re
import subprocess

Fail = None
crew = None

REPO = "home-repo"
RECENTE_DIAS = 3
LOTE = 3
VEREDITO = re.compile(r"Veredito:\s*(\w+)")
ETAPAS = ("impl", "espera_rev", "conserto", "ci", "espera_merge", "total")


def arquivo():
    return os.path.join(crew.STATE, "_log", "ciclo_pr.jsonl")


def clone():
    return os.path.expanduser(crew.load("repos.json")[REPO]["path"])


def gh(*args):
    feito = subprocess.run(["gh", *args], cwd=clone(), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, check=False)
    if feito.returncode != 0:
        raise Fail("gh", (feito.stderr or feito.stdout).strip() or "gh saiu com %d" % feito.returncode)
    return json.loads(feito.stdout)


def utc(texto):
    if not texto:
        return None
    quando = datetime.datetime.fromisoformat(texto.replace("Z", "+00:00"))
    return quando.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def minutos(de, ate):
    if not de or not ate:
        return None
    return round((datetime.datetime.fromisoformat(ate[:-1]) - datetime.datetime.fromisoformat(de[:-1])).total_seconds() / 60, 1)


def checks_do_commit(sha):
    return gh("api", "repos/{owner}/{repo}/commits/%s/check-runs" % sha)["check_runs"]


def ci_do_pr(commits):
    falhas, verde = 0, None
    for i, commit in enumerate(commits):
        checks = checks_do_commit(commit["oid"])
        falhas += sum(1 for c in checks if "Freios" in c["name"] and c["conclusion"] == "failure")
        ultimos = {c["name"]: c for c in sorted(checks, key=lambda c: c["completed_at"] or "")}.values()
        if i == len(commits) - 1 and ultimos and all(c["conclusion"] in ("success", "skipped", "neutral") for c in ultimos):
            verde = utc(max(c["completed_at"] for c in ultimos))
    return falhas, verde


def linhas_de_metricas(numero):
    metricas = crew.module("crew_metricas").gravadas()
    return [m for m in metricas if m.get("pr") == numero or m.get("tarefa") == "rev%d" % numero]


def custo_de(linhas):
    if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "crew_log.py")):
        return None
    custos = [crew.module("crew_log").custo(m) for m in linhas]
    return round(sum(c or 0 for c in custos), 4) if any(c is not None for c in custos) else None


def linha_da_pr(numero):
    pr = gh("pr", "view", str(numero), "--json", "number,title,createdAt,mergedAt,commits,reviews")
    if not pr.get("mergedAt"):
        return None
    commits = pr["commits"]
    metricas = linhas_de_metricas(numero)
    abertos = [utc(m["aberto"]) for m in metricas if m.get("tipo") != "review" and m.get("aberto")]
    revisoes = [dict(at=utc(r["submittedAt"]), veredito=(VEREDITO.search(r["body"]) or [0, "?"])[1]) for r in pr["reviews"]]
    falhas, verde = ci_do_pr(commits)
    marcos = dict(worker_abriu=min(abertos) if abertos else None, primeiro_commit=utc(commits[0]["committedDate"]), pr_aberta=utc(pr["createdAt"]),
                  revisoes=revisoes, ultimo_commit=utc(commits[-1]["committedDate"]), ci_verde=verde, merge=utc(pr["mergedAt"]))
    return dict(pr=numero, titulo=pr["title"], marcos=marcos, **duracoes(marcos), voltas_revisao=sum(1 for r in revisoes if r["veredito"] != "CLEAN"),
                falhas_freios=falhas, tokens=sum((m.get("entrada") or 0) + (m.get("saida") or 0) for m in metricas), custo_usd=custo_de(metricas),
                workers=[m["worker"] for m in metricas])


def duracoes(m):
    inicio = m["worker_abriu"] or m["primeiro_commit"]
    primeira = m["revisoes"][0]["at"] if m["revisoes"] else None
    ultima = m["revisoes"][-1]["at"] if m["revisoes"] else None
    pronto = max(x for x in (m["ci_verde"], ultima) if x) if (m["ci_verde"] or ultima) else None
    conserto = minutos(primeira, m["ultimo_commit"]) if primeira and m["ultimo_commit"] > primeira else 0
    etapas = dict(impl=minutos(inicio, m["pr_aberta"]), espera_rev=minutos(m["pr_aberta"], primeira), conserto=conserto,
                  ci=minutos(m["ultimo_commit"], m["ci_verde"]), espera_merge=minutos(pronto, m["merge"]), total=minutos(inicio, m["merge"]))
    espera = (etapas["espera_rev"] or 0) + (etapas["espera_merge"] or 0)
    return dict(min=etapas, pct_espera=round(100 * espera / etapas["total"], 1) if etapas["total"] else None)


def gravadas():
    linhas = []
    for bruta in crew.file_text(arquivo()).splitlines():
        try:
            linhas.append(json.loads(bruta))
        except ValueError:
            continue
    return [l for l in linhas if isinstance(l, dict)]


def gravar(linha):
    os.makedirs(os.path.dirname(arquivo()), exist_ok=True)
    with open(arquivo(), "a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")


def registrar_prs(numeros):
    feitos = {l["pr"] for l in gravadas()}
    novos = []
    for numero in sorted(set(numeros) - feitos):
        linha = linha_da_pr(numero)
        if linha:
            gravar(linha)
            novos.append(numero)
    return novos


def rodada():
    try:
        desde = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=RECENTE_DIAS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        prs = gh("pr", "list", "--state", "merged", "--limit", "30", "--json", "number,mergedAt,headRefName")
        abertos = {m["branch"] for m in crew.workers()}
        feitos = {l["pr"] for l in gravadas()}
        novos = [p["number"] for p in prs if p["mergedAt"] >= desde and p["headRefName"] not in abertos and p["number"] not in feitos]
        registrar_prs(sorted(novos)[:LOTE])
    except (Fail, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
        return getattr(e, "error", str(e))
    return None


def percentil(valores, p):
    valores = sorted(valores)
    return valores[max(0, math.ceil(p / 100 * len(valores)) - 1)]


def resumo(linhas):
    ordenadas = sorted(linhas, key=lambda l: l["marcos"]["merge"])
    atuais, antes = ordenadas[-10:], ordenadas[-20:-10]
    def celula(grupo, etapa):
        valores = [l["min"][etapa] for l in grupo if l["min"].get(etapa) is not None]
        return "%g/%g" % (percentil(valores, 50), percentil(valores, 90)) if valores else "—"
    filas = [["etapa (min, p50/p90)", "últimas %d" % len(atuais), "%d anteriores" % len(antes)]]
    filas += [[e, celula(atuais, e), celula(antes, e)] for e in ETAPAS]
    for nome, chave in (("% espera", "pct_espera"), ("voltas de revisão", "voltas_revisao"), ("falhas do Freios", "falhas_freios")):
        filas.append([nome] + [("%g/%g" % (percentil(v, 50), percentil(v, 90))) if (v := [l[chave] for l in g if l.get(chave) is not None]) else "—" for g in (atuais, antes)])
    largura = [max(len(f[i]) for f in filas) for i in range(3)]
    return "\n".join("  ".join(c.ljust(largura[i]) if i == 0 else c.rjust(largura[i]) for i, c in enumerate(f)) for f in filas)


def faixa(texto):
    de, _, ate = texto.partition("-")
    return range(int(de), int(ate or de) + 1)


def comando(a):
    if a.reconstruir:
        return "gravadas: %s" % (registrar_prs(list(faixa(a.reconstruir))) or "nenhuma nova")
    linhas = gravadas()
    return resumo(linhas) if linhas else "nenhum ciclo gravado: o vigia grava uma linha a cada merge (`log --ciclo --reconstruir 339-353` refaz as passadas)"


def registrar(sub):
    s = sub.add_parser("log", help="the PR cycle log: `--ciclo` shows p50/p90 per stage, last 10 merges against the 10 before")
    s.add_argument("--ciclo", action="store_true", required=True, help="the cycle of each merged PR, from state/crew/_log/ciclo_pr.jsonl")
    s.add_argument("--reconstruir", metavar="N-M", help="records the already merged PRs N to M from GitHub and the metrics, if not yet in the log")
    s.set_defaults(fn=lambda a: crew.show(comando(a)))
