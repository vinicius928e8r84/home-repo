import json
import os
import re
import subprocess

Fail = None
crew = None

VEREDITO = re.compile(r"^\W*veredito:", re.I | re.M)
SAIDAS = ("peça a revisão desse commit, feche a PR (`gh pr close %d`) ou, se outra PR já contém esse commit, "
          "passe `--herdeira <número dela>`. O --force não pula isto: PR sem dono e sem revisão fica esquecida")


def argumentos(sub, fazer):
    s = sub.add_parser("close", help="close the pane and remove the worktree of a merged worker")
    s.add_argument("name")
    s.add_argument("--force", action="store_true", help="close an unmerged worker, or one whose worktree git cannot remove (the folder is deleted if it is inside ~/worktrees); its branch is kept")
    s.add_argument("--herdeira", type=int, metavar="N", help="a PR aberta N, que já contém o commit da PR sem revisão deste worker")
    s.set_defaults(fn=fazer)


def rodar(argumentos_do_comando, caminho):
    try:
        saida = subprocess.run(argumentos_do_comando, cwd=caminho, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("close", "não consegui conferir a PR do worker (%s); tente de novo" % e) from e
    return saida


def do_gh(caminho, *argumentos_do_gh):
    saida = rodar(["gh", *argumentos_do_gh], caminho)
    try:
        if saida.returncode == 0:
            return json.loads(saida.stdout)
        motivo = (saida.stderr or saida.stdout).strip()[:300]
    except ValueError as e:
        motivo = "resposta ilegível: %s" % e
    raise Fail("close", "não consegui conferir a PR do worker no GitHub (%s); tente de novo" % motivo)


def revisada(pr):
    registros = [r.get("body") or "" for r in pr["comments"] + pr["reviews"] if r.get("authorAssociation") in crew.module("crew_rascunhos").QUEM_REGISTRA]
    return any(VEREDITO.search(corpo) and pr["headRefOid"] in corpo for corpo in registros)


def contida(caminho, commit, herdeira):
    dela = do_gh(caminho, "pr", "view", str(herdeira), "--json", "state,headRefOid")
    if dela["state"] == "CLOSED":
        return False
    rodar(["git", "fetch", "--quiet", "origin", commit, dela["headRefOid"]], caminho)
    return rodar(["git", "merge-base", "--is-ancestor", commit, dela["headRefOid"]], caminho).returncode == 0


def ramos(meta):
    if not os.path.isdir(meta.get("worktree") or ""):
        return [meta["branch"]]
    linhas = rodar(["git", "log", "--walk-reflogs", "--format=%gs", "HEAD"], meta["worktree"]).stdout.splitlines()
    return sorted({meta["branch"], *(linha.split(" to ")[-1] for linha in linhas if linha.startswith("checkout: moving"))})


def recusar_sem_destino(meta, herdeira):
    prs = crew.module("crew_prs")
    caminho = prs.clone_local(meta)
    if not caminho or "github.com" not in rodar(["git", "remote", "get-url", "origin"], caminho).stdout:
        return
    abertas = do_gh(caminho, "pr", "list", "--state", "open", "--limit", "300", "--json", "number,headRefName,headRefOid")
    dele = set(ramos(meta))
    for numero in [aberta["number"] for aberta in abertas if aberta["headRefName"] in dele]:
        pr = do_gh(caminho, "pr", "view", str(numero), "--json", "number,headRefOid,comments,reviews")
        if revisada(pr) or herdeira and herdeira != pr["number"] and contida(caminho, pr["headRefOid"], herdeira):
            continue
        porque = "a PR #%d não contém esse commit; " % herdeira if herdeira else ""
        raise Fail("close", "%s tem a PR #%d aberta e sem revisão no commit %s: %s%s" % (
            meta["name"], pr["number"], pr["headRefOid"][:8], porque, SAIDAS % pr["number"]))


def recusar_fechar(meta, herdeira=None):
    crew.module("crew_prazos").recusar_fechar(meta)
    recusar_sem_destino(meta, herdeira)
