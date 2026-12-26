import json
import os
import re
import subprocess

Fail = None
crew = None

CRIAR = "gh pr create"
LINK = re.compile(r"^https://github\.com/\S+/pull/\d+$", re.M)
CACHES = {"__pycache__", "node_modules", ".ruff_cache", ".last-run.json"}
ESTADO_DO_CREW = re.compile(r"state/crew/(_.+|events\.jsonl|agy-\d+\.reset)")
STASH = re.compile(r"(\S+) (?:WIP on|On) ([^:]+):")
SAIDAS = ("peça a revisão desse commit (ou conserte o que ela achou), feche a PR (`gh pr close %s`) ou, se outra PR já contém esse commit, "
          "passe `--herdeira <número dela>`. O --force não pula isto: PR sem dono e sem revisão fica esquecida")


def argumentos(sub, fazer):
    s = sub.add_parser("close", help="close the pane and remove the worktree of a worker with nothing left to lose: stopped, and either merged or with no commit outside main and no file without commit")
    s.add_argument("name")
    s.add_argument("--force", action="store_true", help="close a worker that is still working or has work outside main, or one whose worktree git cannot remove (the folder is deleted if it is inside ~/worktrees); its branch is kept")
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
    rascunhos = crew.module("crew_rascunhos")
    registros = [r.get("body") or "" for r in pr["comments"] + pr["reviews"] if r.get("authorAssociation") in rascunhos.QUEM_REGISTRA]
    vereditos = {v.strip().upper() for corpo in registros if pr["headRefOid"] in corpo for v in rascunhos.VEREDITO.findall(corpo)}
    return vereditos == {"CLEAN"}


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


def criadas(meta):
    sessao, pedidos, links = crew.module("crew_sessao"), set(), set()
    for caminho in sessao.sessoes_do_worker(crew.module("crew_retomada").pi_dir(meta), meta["worktree"], meta.get("started")):
        for linha in sessao.linhas_de(caminho):
            if CRIAR not in linha and not (pedidos and '"toolResult"' in linha):
                continue
            mensagem = sessao.decodificar(linha).get("message") or {}
            blocos = [b for b in mensagem.get("content") or [] if isinstance(b, dict)]
            pedidos.update(b.get("id") for b in blocos if b.get("type") == "toolCall" and CRIAR in str(b.get("arguments")))
            if mensagem.get("toolCallId") in pedidos:
                links.update(link for b in blocos for link in LINK.findall(b.get("text") or ""))
    return links


def recusar_sem_destino(meta, herdeira):
    prs = crew.module("crew_prs")
    caminho = prs.clone_local(meta)
    if not caminho or "github.com" not in rodar(["git", "remote", "get-url", "origin"], caminho).stdout:
        return
    abertas = do_gh(caminho, "pr", "list", "--state", "open", "--limit", "300", "--json", "url,headRefName")
    dele = set(ramos(meta))
    for link in sorted(criadas(meta) | {aberta["url"] for aberta in abertas if aberta["headRefName"] in dele}):
        pr = do_gh(caminho, "pr", "view", link, "--json", "number,state,headRefOid,comments,reviews")
        if pr["state"] != "OPEN" or revisada(pr) or herdeira and herdeira != pr["number"] and contida(caminho, pr["headRefOid"], herdeira):
            continue
        porque = "a PR #%d não contém esse commit; " % herdeira if herdeira else ""
        raise Fail("close", "%s tem a PR #%d (%s) aberta e sem revisão CLEAN no commit %s: %s%s" % (
            meta["name"], pr["number"], link, pr["headRefOid"][:8], porque, SAIDAS % link))


def recusar_fechar(meta, herdeira=None):
    crew.module("crew_prazos").recusar_fechar(meta)
    recusar_sem_destino(meta, herdeira)


def no_git(meta, pasta, *argumentos_do_git):
    saida = rodar([*crew.git_argv(dict(meta, repo_path=pasta)), *argumentos_do_git], None)
    if saida.returncode != 0:
        raise Fail("close", "não consegui conferir se %s tem trabalho fora de %s (%s); tente de novo ou passe --force" % (
            meta["name"], meta["base"], (saida.stderr or saida.stdout).strip()[:300]))
    return saida.stdout


def plural(quantos, nome):
    return "%d %s%s" % (quantos, nome, "" if quantos == 1 else "s")


def commits_fora(meta, pasta, ponta):
    quantos = int(no_git(meta, pasta, "rev-list", "--count", "%s..%s" % (meta["base"], ponta)))
    return "%s fora de %s" % (plural(quantos, "commit"), meta["base"]) if quantos else None


def e_worktree(meta):
    return crew.worktree_present(meta) and (bool(meta.get("host")) or os.path.exists(os.path.join(meta["worktree"], ".git")))


def descartavel(caminho):
    return bool(CACHES & set(caminho.split("/")) or ESTADO_DO_CREW.fullmatch(caminho))


def ignorados(meta, pasta):
    linhas = no_git(meta, pasta, "status", "--porcelain", "-z", "--ignored").split("\0")
    achados = [linha[3:] for linha in linhas if linha.startswith("!! ") and not descartavel(linha[3:])]
    if not any(achado.endswith("/") for achado in achados):
        return achados
    dentro = no_git(meta, pasta, "--literal-pathspecs", "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", *achados).split("\0")
    return [caminho for caminho in dentro if caminho and not descartavel(caminho)]


def commits_soltos(meta, pasta):
    andou = set(no_git(meta, pasta, "log", "--walk-reflogs", "--format=%H", "HEAD").split())
    de_branch = andou & set(no_git(meta, pasta, "log", "--walk-reflogs", "--format=%H", "--branches").split())
    if andou == de_branch:
        return []
    return no_git(meta, pasta, "rev-list", *sorted(andou), "--not", "HEAD", "--branches", "--remotes", "--tags", *sorted(de_branch)).split()


def no_stash(meta, pasta, atual):
    feitos = [STASH.match(linha) for linha in no_git(meta, pasta, "stash", "list", "--format=%gd %gs").splitlines()]
    dele = {atual, *ramos(meta)}
    return ["o stash %s, feito em %s, fica no clone" % feito.groups() for feito in feitos if feito and feito.group(2) in dele]


def da_pasta(meta, pasta, atual):
    motivos = []
    fora = atual != meta["branch"] and commits_fora(meta, pasta, "HEAD")
    if fora:
        motivos.append("a pasta está em %s, com %s" % (atual, fora))
    perdidos = commits_soltos(meta, pasta)
    if perdidos:
        motivos.append("a pasta tem %s fora de qualquer branch (%s)" % (plural(len(perdidos), "commit"), ", ".join(sha[:10] for sha in perdidos[:3])))
    soltos = [linha[3:] for linha in no_git(meta, pasta, "status", "--porcelain", "--untracked-files=all").splitlines()]
    if soltos:
        motivos.append("a pasta tem %s sem commit (%s)" % (plural(len(soltos), "arquivo"), ", ".join(soltos[:3])))
    escondidos = ignorados(meta, pasta)
    if escondidos:
        motivos.append("fechar apagaria %s que o git ignora (%s)" % (plural(len(escondidos), "arquivo"), ", ".join(escondidos[:3])))
    return motivos


def em_servico(meta):
    estado = crew.worker_state(meta)
    motivos = {"working": ["está trabalhando agora"], "starting": [] if meta.get("error") else ["ainda está começando"]}.get(estado, [])
    pesados = [ficha for ficha in crew.module("crew_pesado").fichas() if ficha["worker"] == meta["name"]]
    return motivos + ["tem um comando pesado %s (%s)" % ("rodando" if ficha["estado"] == "roda" else "na fila", ficha["comando"]) for ficha in pesados]


def recusar_com_trabalho(meta):
    motivos, avisos = [], []
    if e_worktree(meta):
        atual = no_git(meta, meta["worktree"], "rev-parse", "--abbrev-ref", "HEAD").strip()
        motivos, avisos = da_pasta(meta, meta["worktree"], atual), no_stash(meta, meta["worktree"], atual)
    fora = commits_fora(meta, meta["repo_path"], "refs/heads/" + meta["branch"])
    if fora:
        motivos.append("a branch %s tem %s" % (meta["branch"], fora))
    if motivos:
        raise Fail("close", "%s ainda tem trabalho: %s. Mescle ou guarde isso, ou passe --force para apagar a pasta assim mesmo" % (meta["name"], "; ".join(motivos + avisos)))
    servico = em_servico(meta)
    if servico:
        raise Fail("close", "%s %s. Espere terminar, ou passe --force para fechar assim mesmo" % (meta["name"], " e ".join(servico)))
    return avisos
