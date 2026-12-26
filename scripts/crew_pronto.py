import json
import os
import subprocess
import time

Fail = None
crew = None

PASSO = "pronto"
CAMPOS = "number,title,state,isDraft,headRefOid,statusCheckRollup"
REGISTRO = "Registro da PR"
GRAVIDADE = ("ok", "rodando", "falhou")
SEM_PROTECAO = ("HTTP 404", "Upgrade to GitHub Pro")
SONDA_SEGUNDOS = 30
LIMITE_SEGUNDOS = 3600
AJUDA = ("a worker's request for review: checks that nothing is left uncommitted, that the PR head is this commit, and that the CI is green; "
         "waits by itself while the CI runs, then tells the chief. Otherwise it says what is missing and asks for nothing")


def rodar(*comando):
    try:
        saida = subprocess.run(comando, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail(PASSO, "o %s não respondeu (%s)" % (comando[0], e)) from e
    if saida.returncode != 0:
        raise Fail(PASSO, "%s: %s" % (" ".join(comando[:3]), (saida.stderr or saida.stdout).strip()[:300]))
    return saida.stdout


def ler(numero):
    return json.loads(rodar("gh", "pr", "view", str(numero), "--json", CAMPOS))


def exigidos():
    regra = rodar("gh", "repo", "view", "--json", "defaultBranchRef", "-q", ".defaultBranchRef.name").strip()
    try:
        contextos = json.loads(rodar("gh", "api", "repos/{owner}/{repo}/branches/%s/protection/required_status_checks" % regra))["contexts"]
    except Fail as e:
        if any(sinal in e.error for sinal in SEM_PROTECAO):
            return set()
        raise
    return set(contextos) - {REGISTRO}


def conferir_o_que_foi_enviado(pr):
    if pr["state"] != "OPEN":
        raise Fail(PASSO, "a PR #%d não está aberta (%s)" % (pr["number"], pr["state"]))
    soltos = rodar("git", "status", "--porcelain").splitlines()
    if soltos:
        raise Fail(PASSO, "%d arquivo(s) fora do commit: %s. Faça commit e push, ou apague o que não é da PR" % (len(soltos), ", ".join(x[3:] for x in soltos[:5])))
    aqui = rodar("git", "rev-parse", "HEAD").strip()
    if aqui != pr["headRefOid"]:
        raise Fail(PASSO, "a PR #%d está em %s e a sua pasta em %s: faça push, ou rode na pasta da PR" % (pr["number"], pr["headRefOid"][:8], aqui[:8]))


def vereditos(pr):
    prs, piores = crew.module("crew_prs"), {}
    for check in prs.mais_novos(pr.get("statusCheckRollup") or []):
        nome = prs.nome_do_check(check)
        piores[nome] = max(piores.get(nome, "ok"), prs.veredito_do_check(check), key=GRAVIDADE.index)
    piores.pop(REGISTRO, None)
    return piores


def faltam(pr, obrigatorios):
    prs, por_nome = crew.module("crew_prs"), vereditos(pr)
    if prs.so_falta_o_e2e(pr):
        por_nome.pop(prs.TESTES_OK)
        obrigatorios = {nome for nome in obrigatorios if not prs.E2E_EXIGIDO.fullmatch(nome)}
    falhou = sorted(nome for nome, v in por_nome.items() if v == "falhou")
    if falhou:
        raise Fail(PASSO, "o CI falhou em %s: conserte antes de pedir a revisão" % ", ".join(falhou))
    rodando = {nome for nome, v in por_nome.items() if v == "rodando"}
    return sorted(rodando | (obrigatorios - por_nome.keys())) or ([] if por_nome else ["nenhum check começou"])


def esperar(numero):
    obrigatorios, fim = exigidos(), time.monotonic() + LIMITE_SEGUNDOS
    while True:
        pr = ler(numero)
        conferir_o_que_foi_enviado(pr)
        pendentes = faltam(pr, obrigatorios)
        if not pendentes:
            return pr
        if time.monotonic() >= fim:
            raise Fail(PASSO, "o CI não terminou em %d min: %s" % (LIMITE_SEGUNDOS // 60, ", ".join(pendentes)))
        time.sleep(SONDA_SEGUNDOS)


def comando(a):
    nome = os.environ.get("CREW_AGENT_NAME")
    if not nome:
        raise Fail(PASSO, "é o worker que pede a revisão, do painel dele")
    pr = esperar(a.pr)
    alvo = "%s#%d" % (crew.read_meta(nome)["repo"], pr["number"])
    prs = crew.module("crew_prs")
    ci = "CI verde, mas %s" % prs.FALTA_E2E if prs.so_falta_o_e2e(pr) else "CI verde"
    crew.module("crew_conversa").notice(nome, "PRONTA PARA REVISÃO: %s no head %s, %s; nada fora do commit. %s" % (alvo, pr["headRefOid"], ci, pr["title"]))
    return dict(ok=True, pr=alvo, head=pr["headRefOid"], next="a revisão foi pedida: não mude este head até o veredito")


def registrar(sub):
    s = sub.add_parser(PASSO, help=AJUDA)
    s.add_argument("--pr", type=int, required=True, help="the PR number, in the repo of this folder")
    s.set_defaults(fn=comando)
