import json
import os
import re
import shlex
import subprocess
import time

import base
import trabalho

SEM_RELATORIO, ENVIOS, ESPERA_ENVIO = 44, 3, 5
SEM_LER = "não consegui ler os commits"


def clone_na_vps(repo):
    return os.path.expanduser(trabalho.repos_do_crew()[repo]["path"])


def trazer_relatorio(nome, worker):
    ficha = "crew-state/%s" % shlex.quote(worker)
    try:
        lido = base.no_pod(nome, "cd %s && { [ -e report.md ] || exit %d; } && cat report.md" % (ficha, SEM_RELATORIO), 25)
    except subprocess.TimeoutExpired:
        lido = subprocess.CompletedProcess([], 255, "", "sem resposta em 25 s")
    if lido.returncode == 0:
        with open(base.caminho("relatorios/%s.md" % worker), "w", encoding="utf-8") as f:
            f.write(lido.stdout)
    elif lido.returncode != SEM_RELATORIO:
        base.anotar("%s: não li o relatório de %s: %s" % (nome, worker, lido.stderr[-200:]))
    return lido.returncode in (0, SEM_RELATORIO)


def coletar(nome):
    certo = True
    for repo in base.REPOS:
        ambiente = dict(os.environ, GIT_SSH_COMMAND="ssh -F %s -o BatchMode=yes" % shlex.quote(base.caminho("ssh.config")), GIT_TERMINAL_PROMPT="0")
        feito = subprocess.run(["git", "-C", clone_na_vps(repo), "-c", "fetch.fsckObjects=true", "fetch", "--quiet", "--no-tags", "--no-write-fetch-head",
                                "%s:%s" % (nome, repo), "+refs/heads/pi/*:refs/pods/%s/*" % nome], env=ambiente, capture_output=True, text=True, timeout=120, check=False)
        if feito.returncode:
            certo = False
            base.anotar("%s: não busquei %s: %s" % (nome, repo, feito.stderr[-200:]))
    os.makedirs(base.caminho("relatorios"), exist_ok=True)
    guardadas = {t.get("worker") for t in base.ler()["tarefas"] if t["estado"] == "pronta"}
    for meta in trabalho.do_pod(nome):
        if meta["name"] in guardadas and trabalho.relatorio_na_vps(meta["name"]):
            continue
        certo = trazer_relatorio(nome, meta["name"]) and certo
    return certo


def git(repo, *args, prazo=120):
    return subprocess.run(["git", "-C", clone_na_vps(repo), *args], capture_output=True, text=True, errors="replace", timeout=prazo, check=False)


def fica_na_vps(worker):
    tarefa = re.sub(r"^(pm|home)-|-r\d+$", "", worker)
    achadas = [t for t in base.ler()["tarefas"] if worker == t.get("worker") or tarefa == t["tarefa"]]
    return not achadas or any(t.get("publicar") is False for t in achadas)


def motivo_para_segurar(repo, intervalo):
    mudou = git(repo, "log", "-p", "--no-ext-diff", "--no-textconv", "--text", "--format=%B", intervalo)
    arquivos = git(repo, "log", "--name-only", "--format=", intervalo)
    if mudou.returncode or arquivos.returncode:
        return SEM_LER
    if base.segredo() in mudou.stdout or base.FORMA_DO_SEGREDO.search(mudou.stdout):
        return "há um segredo nos commits"
    if any(a.startswith((".github/", '".github/')) for a in arquivos.stdout.splitlines()):
        return "mexe em .github, que roda com os segredos do GitHub"
    return None


def publicar(nome, meta):
    repo, branch = meta["repo"], meta["branch"]
    ref = "refs/pods/%s/%s" % (nome, branch.removeprefix("pi/"))
    ponta = git(repo, "rev-parse", "--verify", "--quiet", ref).stdout.strip()
    if repo not in base.REPOS or not ponta or base.ler().get("publicadas", {}).get(meta["name"]) == ponta:
        return True
    de_onde = trabalho.tarefa_do(meta["name"]).get("base", "main")
    git(repo, "fetch", "--quiet", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (de_onde, de_onde))
    intervalo = "origin/%s..%s" % (de_onde, ponta)
    lidos = git(repo, "log", "--reverse", "--format=%s", intervalo)
    assuntos = lidos.stdout.splitlines()
    if not lidos.returncode and not assuntos:
        return True
    motivo = SEM_LER if lidos.returncode else "a tarefa pede para não publicar" if fica_na_vps(meta["name"]) else motivo_para_segurar(repo, intervalo)
    certo = motivo != SEM_LER
    if not motivo and os.environ.get("PODS_API_FALSA"):
        motivo = "é um ensaio"
    elif not motivo:
        motivo = enviar(repo, (trabalho.tarefa_do(meta["name"]).get("avanca") or branch, de_onde), ponta, assuntos[0])
        certo = not motivo
    if certo:
        with base.mudar() as estado:
            estado.setdefault("publicadas", {})[meta["name"]] = ponta
    avisar = base.avisar if certo else base.avisar_sem_repetir
    avisar("%s: %s" % (meta["name"], "NÃO enviei: %s. Está na VPS, em %s" % (motivo, ref) if motivo else "branch %s enviada, PR em rascunho" % branch))
    return certo


def enviar(repo, ramos, ponta, titulo):
    branch, de_onde = ramos
    enviado = git(repo, "push", "origin", "%s:refs/heads/%s" % (ponta, branch), prazo=300)
    if enviado.returncode:
        return "o push falhou: %s" % enviado.stderr[-200:]
    dono = ["-R", "vinicius928e8r84/" + repo]
    aberta = subprocess.run(["gh", "pr", "list", *dono, "--head", branch, "--json", "number"], capture_output=True, text=True, timeout=60, check=False)
    if aberta.returncode == 0 and json.loads(aberta.stdout):
        return None
    feita = subprocess.run(["gh", "pr", "create", *dono, "--draft", "--head", branch, "--base", de_onde, "--title", titulo, "--body",
                            "Feito num pod alugado e enviado pela VPS. Falta conferir: os testes daqui e a revisão."], capture_output=True, text=True, timeout=60, check=False)
    return None if feita.returncode == 0 else "a branch subiu, mas a PR não abriu: %s" % feita.stderr[-200:]


def publicar_sem_cair(nome, meta):
    try:
        return publicar(nome, meta)
    except Exception as e:
        base.avisar_sem_repetir("%s: NÃO enviei: %r" % (meta["name"], e))
        return False


def publicar_todos(nome, metas):
    return all([publicar_sem_cair(nome, meta) for meta in metas])


def publicar_insistindo(nome, metas):
    for vez in range(ENVIOS):
        time.sleep(ESPERA_ENVIO if vez else 0)
        if publicar_todos(nome, metas):
            return True
    return False


SALVAR = """[ -d worktrees ] || exit 0
cd worktrees || exit 1
falhou=0
for p in */; do
  [ -d "$p" ] || continue
  git -C "$p" add -A && { git -C "$p" diff --cached --quiet || git -C "$p" commit -q --no-verify -m 'WIP: o pod fechou antes do fim'; } && continue
  echo "não salvei $p" >&2
  falhou=1
done
exit $falhou"""


def salvar(nome):
    feito = base.no_pod(nome, SALVAR, 60)
    if feito.returncode:
        base.anotar("%s: %s" % (nome, feito.stderr[-300:]))
    return feito.returncode == 0


def fechar_workers(nome):
    for meta in trabalho.do_pod(nome):
        fechado = trabalho.crew("close", meta["name"], "--force", prazo=90)
        if not fechado.get("ok"):
            base.anotar("%s: o crew não fechou %s: %s" % (nome, meta["name"], fechado.get("error")))
    return True


def deu_o_passo(nome, passo, fazer):
    try:
        certo = fazer()
    except Exception as e:
        certo = False
        base.anotar("%s: %s: %r" % (nome, passo, e))
    if not certo:
        base.avisar_sem_repetir("%s: não consegui %s" % (nome, passo))
    return certo


def despedir(nome):
    metas = trabalho.do_pod(nome)
    salvou = deu_o_passo(nome, "salvar o que faltava", lambda: salvar(nome))
    buscou = deu_o_passo(nome, "buscar os commits e os relatórios", lambda: coletar(nome))
    if buscou:
        deu_o_passo(nome, "enviar as branches", lambda: publicar_insistindo(nome, metas))
    if not (salvou and buscou):
        base.avisar_sem_repetir("%s: não fechei nenhum agente, para não perder trabalho" % nome)
        return False
    deu_o_passo(nome, "fechar os workers", lambda: fechar_workers(nome))
    return True
