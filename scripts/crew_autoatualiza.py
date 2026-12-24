import fnmatch
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import types

Fail = None
crew = None

INTERVALO = 60
ETIQUETA = "precisa-atualizar"
EVENTO = "pr_conflito"
AVISAM = {"conflito", "sem_identidade", "revisada", "com_worker"}
CAMPOS = "number,headRefName,headRefOid,isCrossRepository,mergeStateStatus"
AUTORIA_DO_AMBIENTE = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
SEM_IDENTIDADE = "o clone não tem user.name e user.email configurados; não empurrei"
REVISADA = "head com CLEAN registrado; não empurrei, porque head novo invalida a revisão"
RECADO = "Vigia: a PR %s está em conflito com a main. O ramo é seu, então não mexi nele. Traga a main você mesmo; se a PR já está em revisão ou CLEAN, fale antes com o chief."
CLEAN = re.compile(r"^\W*veredito:[ \t*_`]*clean\b", re.I | re.M)


def executar(cmd, cwd):
    ambiente = {nome: valor for nome, valor in os.environ.items() if nome not in AUTORIA_DO_AMBIENTE}
    try:
        feito = subprocess.run(cmd, cwd=cwd, env=ambiente, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return feito.returncode, (feito.stdout if feito.returncode == 0 else feito.stdout + feito.stderr).rstrip()


def git(cwd, *args):
    return executar(["git"] + list(args), cwd)


def gh(cwd, *args):
    return executar(["gh"] + list(args), cwd)


def arquivo():
    return os.path.join(crew.STATE, "autoatualiza.json")


def em_conflito(caminho):
    codigo, saida = gh(caminho, "pr", "list", "--state", "open", "--limit", "100", "--json", CAMPOS)
    if codigo != 0:
        raise Fail("gh", saida)
    return [pr for pr in json.loads(saida) if pr.get("mergeStateStatus") == "DIRTY" and not pr.get("isCrossRepository")]


def juntar(pasta, nome):
    partes = []
    for estagio in "213":
        codigo, texto = git(pasta, "show", ":%s:%s" % (estagio, nome))
        partes.append(texto + "\n" if codigo == 0 and texto else "")
    with tempfile.TemporaryDirectory() as aqui:
        for rotulo, texto in zip("obt", partes):
            with open(os.path.join(aqui, rotulo), "w", encoding="utf-8", newline="") as f:
                f.write(texto)
        git(aqui, "merge-file", "--union", "o", "b", "t")
        shutil.copyfile(os.path.join(aqui, "o"), os.path.join(pasta, nome))
    git(pasta, "add", nome)


def resolver(pasta, arquivos, uniao):
    if not all(any(fnmatch.fnmatch(nome, padrao) for padrao in uniao) for nome in arquivos):
        return False
    for nome in arquivos:
        juntar(pasta, nome)
    return True


def sem_identidade(caminho):
    return not all(git(caminho, "config", "--get", campo)[1] for campo in ("user.name", "user.email"))


def juntar_a_main(pasta, base):
    if git(pasta, "merge", "--no-edit", "origin/%s" % base)[0] == 0:
        return None
    presos = git(pasta, "diff", "--name-only", "--diff-filter=U")[1].split()
    if resolver(pasta, presos, crew.load("autoatualiza.json").get("uniao", [])) and git(pasta, "commit", "--no-edit")[0] == 0:
        return None
    return presos


def empurrar(pasta, local, ramo):
    codigo, saida = git(pasta, "push", "origin", "refs/heads/%s:refs/heads/%s" % (local, ramo))
    if codigo == 0:
        return "atualizada", []
    return "conflito", ["push recusado: %s" % " ".join(saida.split())[:300]]


def tentar(caminho, pr, base, enviar):
    ramo = pr["headRefName"]
    local = "autoatualiza/%s" % ramo
    if sem_identidade(caminho):
        return "sem_identidade", [SEM_IDENTIDADE]
    if git(caminho, "fetch", "origin", ramo, base)[0] != 0:
        return "sem_ramo", []
    pasta = tempfile.mkdtemp(prefix="autoatualiza-")
    try:
        if git(caminho, "worktree", "add", "--no-track", "-B", local, pasta, "origin/%s" % ramo)[0] != 0:
            return "sem_ramo", []
        presos = juntar_a_main(pasta, base)
        if presos is not None:
            return "conflito", presos
        return empurrar(pasta, local, ramo) if enviar else ("limpo", [])
    finally:
        shutil.rmtree(pasta, ignore_errors=True)
        git(caminho, "worktree", "prune")
        git(caminho, "branch", "-D", local)


def ja_revisada(caminho, pr):
    codigo, saida = gh(caminho, "pr", "view", str(pr["number"]), "--json", "comments,reviews")
    if codigo != 0:
        raise Fail("gh", saida)
    lido = json.loads(saida)
    textos = [item.get("body") or "" for item in lido.get("comments", []) + lido.get("reviews", [])]
    return any(CLEAN.search(texto) and pr["headRefOid"] in texto for texto in textos)


def pastas_no_ramo(caminho, ramo):
    blocos = git(caminho, "worktree", "list", "--porcelain")[1].split("\n\n")
    return {os.path.realpath(bloco.splitlines()[0][len("worktree "):]) for bloco in blocos if "branch refs/heads/%s" % ramo in bloco.splitlines()}


def worker_do_ramo(repo, caminho, ramo):
    pastas = pastas_no_ramo(caminho, ramo)
    for meta in crew.workers():
        if meta["repo"] == repo and (meta["branch"] == ramo or os.path.realpath(meta["worktree"]) in pastas):
            return meta["name"]
    return None


def cuidar(onde, pr, enviar):
    repo, caminho, base = onde
    try:
        if ja_revisada(caminho, pr):
            return "revisada", [REVISADA]
    except (Fail, ValueError) as e:
        return "nao_li", [getattr(e, "error", str(e))]
    dono = worker_do_ramo(repo, caminho, pr["headRefName"])
    return ("com_worker", [dono]) if dono else tentar(caminho, pr, base, enviar)


def avisou_o_worker(nome, chave):
    try:
        crew.cmd_tell(types.SimpleNamespace(name=nome, message=RECADO % chave))
    except Fail:
        return False
    return True


def para_o_chief(chave, resultado, arquivos):
    if resultado != "com_worker":
        return arquivos
    return None if avisou_o_worker(arquivos[0], chave) else ["ramo do worker %s, que não recebeu o aviso; não empurrei" % arquivos[0]]


def etiquetar(caminho, pr):
    gh(caminho, "label", "create", ETIQUETA, "--color", "d93f0b")
    gh(caminho, "pr", "edit", str(pr["number"]), "--add-label", ETIQUETA)


def repos_com_clone():
    for repo, dados in crew.load("repos.json").items():
        caminho = os.path.expanduser(dados.get("path", ""))
        if os.path.isdir(caminho):
            yield repo, caminho, dados.get("default_branch", "main")


def pendentes(caminho, base):
    prs = em_conflito(caminho)
    fetch = git(caminho, "fetch", "origin", base)
    if fetch[0] != 0:
        raise Fail("git", fetch[1])
    return git(caminho, "rev-parse", "origin/%s" % base)[1], prs


def avisar(onde, pr, achado, estado):
    chave, resultado, arquivos = achado
    marca = pr.get("headRefOid") if resultado == "conflito" else "%s %s" % (pr.get("headRefOid"), resultado)
    if resultado not in AVISAM or estado["avisadas"].get(chave) == marca:
        return []
    estado["avisadas"][chave] = marca
    if resultado == "conflito":
        etiquetar(onde[1], pr)
    textos = para_o_chief(chave, resultado, arquivos)
    return [] if textos is None else [dict(repo=onde[0], pr=pr["number"], arquivos=textos)]


def tratar(onde, enviar, estado):
    repo, caminho, base = onde
    alvo, prs = pendentes(caminho, base)
    pular = crew.load("autoatualiza.json").get("pular", [])
    feito, novos = [], []
    for pr in prs:
        chave = "%s#%d" % (repo, pr["number"])
        if chave in pular or (enviar and estado["tentativas"].get(chave) == alvo):
            continue
        achado = (chave, *cuidar(onde, pr, enviar))
        feito.append(achado)
        if enviar and achado[1] != "nao_li":
            estado["tentativas"][chave] = alvo
            novos += avisar(onde, pr, achado, estado)
    return feito, novos


def rodada(agora=None, enviar=True):
    agora = time.time() if agora is None else agora
    estado = crew.file_state(arquivo())
    if enviar and agora - estado.get("t", 0) < INTERVALO:
        return None
    estado["t"] = agora
    estado.setdefault("tentativas", {})
    estado.setdefault("avisadas", {})
    feito, erros, novos = [], [], []
    for onde in repos_com_clone():
        try:
            f, n = tratar(onde, enviar, estado)
            feito += f
            novos += n
        except (Fail, ValueError) as e:
            erros.append("%s: %s" % (onde[0], getattr(e, "error", e)))
    erros += ["%s: não li a revisão, não empurrei: %s" % (chave, textos[0]) for chave, resultado, textos in feito if resultado == "nao_li"]
    if novos:
        crew.emit(EVENTO, "autoatualiza", prs=novos)
    if enviar:
        os.makedirs(crew.STATE, exist_ok=True)
        crew.write_text(arquivo(), json.dumps(estado))
    return dict(feito=feito, erros=erros)
