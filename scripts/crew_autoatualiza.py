import fnmatch
import json
import os
import shutil
import subprocess
import tempfile
import time

Fail = None
crew = None

INTERVALO = 300
ETIQUETA = "precisa-atualizar"
EVENTO = "pr_conflito"
CAMPOS = "number,headRefName,headRefOid,isCrossRepository,mergeStateStatus"
IDENTIDADE = ["-c", "user.name=crew", "-c", "user.email=crew@localhost"]


def executar(cmd, cwd, entrada=None):
    try:
        feito = subprocess.run(cmd, cwd=cwd, input=entrada, capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return feito.returncode, (feito.stdout + feito.stderr).rstrip()


def git(cwd, *args):
    return executar(["git"] + list(IDENTIDADE) + list(args), cwd)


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


def tentar(caminho, pr, base, enviar):
    ramo = pr["headRefName"]
    if git(caminho, "fetch", "origin", ramo, base)[0] != 0:
        return "sem_ramo", []
    pasta = tempfile.mkdtemp(prefix="autoatualiza-")
    try:
        if git(caminho, "worktree", "add", "--detach", pasta, "FETCH_HEAD")[0] != 0:
            return "sem_ramo", []
        git(pasta, "reset", "--hard", "origin/%s" % ramo)
        codigo, _ = git(pasta, "merge", "--no-edit", "origin/%s" % base)
        if codigo != 0:
            presos = git(pasta, "diff", "--name-only", "--diff-filter=U")[1].split()
            if not resolver(pasta, presos, crew.load("autoatualiza.json").get("uniao", [])):
                return "conflito", presos
            if git(pasta, "commit", "--no-edit")[0] != 0:
                return "conflito", presos
        if not enviar:
            return "limpo", []
        if git(pasta, "push", "origin", "HEAD:refs/heads/%s" % ramo)[0] != 0:
            return "conflito", ["push"]
        return "atualizada", []
    finally:
        shutil.rmtree(pasta, ignore_errors=True)
        git(caminho, "worktree", "prune")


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


def tratar(onde, enviar, estado):
    repo, caminho, base = onde
    alvo, prs = pendentes(caminho, base)
    pular = crew.load("autoatualiza.json").get("pular", [])
    feito, novos = [], []
    for pr in prs:
        chave = "%s#%d" % (repo, pr["number"])
        if chave in pular or (enviar and estado["tentativas"].get(chave) == alvo):
            continue
        resultado, arquivos = tentar(caminho, pr, base, enviar)
        feito.append((chave, resultado, arquivos))
        if not enviar:
            continue
        estado["tentativas"][chave] = alvo
        if resultado == "conflito" and estado["avisadas"].get(chave) != pr.get("headRefOid"):
            estado["avisadas"][chave] = pr.get("headRefOid")
            etiquetar(caminho, pr)
            novos.append(dict(repo=repo, pr=pr["number"], arquivos=arquivos))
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
    if novos:
        crew.emit(EVENTO, "autoatualiza", prs=novos)
    if enviar:
        os.makedirs(crew.STATE, exist_ok=True)
        crew.write_text(arquivo(), json.dumps(estado))
    return dict(feito=feito, erros=erros)
