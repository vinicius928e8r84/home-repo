import json
import subprocess

Fail = None
crew = None

CAMPOS = "number,title,headRefName,headRefOid,isDraft,state,updatedAt,statusCheckRollup"


def listar(remote):
    prs = crew.module("time_prs")
    try:
        saida = subprocess.run(["gh", "pr", "list", "-R", remote, "--state", "open", "--limit", prs.ABERTAS, "--json", CAMPOS],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("gh", str(e)) from e
    if saida.returncode != 0:
        raise Fail("gh", (saida.stderr or saida.stdout).strip() or "exit %d" % saida.returncode)
    return json.loads(saida.stdout)


def falhos(pr):
    prs = crew.module("time_prs")
    return [dict(nome=c.get("name") or c.get("context") or "", link=c.get("detailsUrl") or c.get("targetUrl") or "")
            for c in pr.get("statusCheckRollup") or [] if prs.veredito_do_check(c) == "falhou"]


def linha(repo, pr, workers):
    prs = crew.module("time_prs")
    autor = sorted((m for m in workers if m["repo"] == repo and m.get("branch") == pr["headRefName"]), key=lambda m: not m.get("closed"))
    revisores = [m["name"] for m in workers if not m.get("closed") and m.get("type") == "review"
                 and prs.tem_revisor({(m["repo"], m.get("done_when", ""))}, repo, pr["number"])]
    return dict(repo=repo, number=pr["number"], title=pr.get("title", ""), head=pr["headRefOid"], estado=prs.estado(pr),
                falhos=falhos(pr), atualizada=pr.get("updatedAt"), autor=autor[-1]["name"] if autor else None,
                autor_fechado=bool(autor and autor[-1].get("closed")), revisores=revisores)


def triagem():
    workers = crew.workers(True)
    linhas, erros = [], {}
    for repo, dados in crew.load("repos.json").items():
        try:
            linhas += [linha(repo, pr, workers) for pr in listar(dados["remote"])]
        except (Fail, ValueError, KeyError) as e:
            erros[repo] = str(getattr(e, "error", e))
    return dict(ok=not erros, prs=linhas, erros=erros)


def main():
    print(json.dumps(triagem(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    from scripts import crew as principal

    principal.module("time_triagem").main()
