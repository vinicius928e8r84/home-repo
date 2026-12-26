import json
import os
import re
import subprocess

Fail = None
crew = None

PASSO = "mesclar"
REPO_PADRAO = "home-repo"
CAMPOS = "state,isDraft,headRefOid,mergeStateStatus,statusCheckRollup"
FALHA_SEGUNDOS = 300
LIMITE_SEGUNDOS = 7200
TENTATIVAS = 3
AJUDA = ("queue a PR to be merged by the vigia: it waits for every check, merges only that head, and tells the chief how it ended. "
         "Never uses the API or --admin")


def pasta():
    return os.path.join(crew.STATE, "_mesclar")


def caminho(alvo):
    return os.path.join(pasta(), "%s-%d.json" % (alvo.slug.replace("/", "_"), alvo.numero))


def pedidos():
    nomes = sorted(os.listdir(pasta())) if os.path.isdir(pasta()) else []
    return [os.path.join(pasta(), nome) for nome in nomes if nome.endswith(".json")]


def trancado():
    return crew.module("crew_fila").trancar(pasta(), PASSO, "os pedidos de merge estão trancados")


def gravar(arquivo, ficha):
    crew.write_text(arquivo, json.dumps(ficha, ensure_ascii=False))


def gh(ficha, acao, *opcoes, alvo="pr", numero=None):
    try:
        return subprocess.run(["gh", alvo, acao, str(numero or ficha["numero"]), "-R", ficha["slug"], *opcoes], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail(PASSO, "o gh não respondeu (%s)" % e) from e


def ler(ficha):
    saida = gh(ficha, "view", "--json", CAMPOS)
    if saida.returncode != 0:
        raise Fail(PASSO, "não li a PR %s: %s" % (ficha["pr"], (saida.stderr or saida.stdout).strip()[:300]))
    try:
        return json.loads(saida.stdout)
    except ValueError as e:
        raise Fail(PASSO, "resposta do gh ilegível para a PR %s (%s)" % (ficha["pr"], e)) from e


def execucao_de(check):
    achada = re.search(r"/runs/(\d+)", check.get("detailsUrl") or "")
    return achada.group(1) if achada else None


def nome_da_execucao(check):
    execucao = execucao_de(check)
    return "%s%s" % (check.get("name") or check.get("context"), " (execução %s)" % execucao if execucao else "")


def checks_por_veredito(pr):
    prs = crew.module("crew_prs")
    por = {}
    for check in pr.get("statusCheckRollup") or []:
        por.setdefault(prs.veredito_do_check(check), []).append(nome_da_execucao(check))
    return por


def fim_da_pr(ficha, pr):
    outro_head = pr["headRefOid"] != ficha["head"]
    if pr["state"] == "MERGED":
        if outro_head:
            return "foi juntada por fora da fila com OUTRO commit, %s, e não o %s que você conferiu. Confira o que entrou" % (
                pr["headRefOid"][:8], ficha["head"][:8])
        return "MESCLADA"
    if pr["state"] != "OPEN":
        return "NÃO mesclada: a PR foi fechada"
    if outro_head:
        return "NÃO mesclada: o head mudou de %s para %s. Confira o commit novo e peça de novo" % (ficha["head"][:8], pr["headRefOid"][:8])
    return {"DIRTY": "NÃO mesclada: tem conflito com a main", "BEHIND": "NÃO mesclada: a branch está atrás da main"}.get(pr["mergeStateStatus"])


def registro_velho(pr):
    prs = crew.module("crew_prs")
    registros = [c for c in pr.get("statusCheckRollup") or [] if c.get("name") == prs.REGISTRO]
    verde = max((c.get("completedAt") or "" for c in registros if prs.veredito_do_check(c) == "ok"), default="")
    return [e for c in registros if prs.veredito_do_check(c) == "falhou" and (c.get("completedAt") or "") < verde and (e := execucao_de(c))]


def reexecutar_o_velho(ficha, pr):
    feitas = ficha.setdefault("reexecutadas", [])
    nova = next((e for e in registro_velho(pr) if e not in feitas), None)
    if not nova:
        return False
    feitas.append(nova)
    return gh(ficha, "rerun", alvo="run", numero=nova).returncode == 0


def fim_da_espera(ficha, pr, agora):
    por = checks_por_veredito(pr)
    if "rodando" not in por and reexecutar_o_velho(ficha, pr):
        ficha["falha_desde"] = None
        return None
    falhou = por.get("falhou", []) if "rodando" not in por else []
    ficha["falha_desde"] = (ficha.get("falha_desde") or agora) if falhou else None
    if falhou and agora - ficha["falha_desde"] >= FALHA_SEGUNDOS:
        return ("NÃO mesclada: check vermelho ou cancelado em %s. Se for execução antiga, rode `gh run rerun <execução> -R %s`, uma por vez, "
                "e peça de novo" % (", ".join(falhou[:6]), ficha["slug"]))
    if agora - ficha["pedida"] >= LIMITE_SEGUNDOS:
        return "NÃO mesclada: parou em %s por %d min%s" % (pr["mergeStateStatus"], LIMITE_SEGUNDOS // 60, "; " + ficha["erro"] if ficha.get("erro") else "")
    return None


def juntar(ficha):
    feito = gh(ficha, "merge", "--merge", "--match-head-commit", ficha["head"])
    depois = ler(ficha)
    if depois["state"] == "MERGED":
        return fim_da_pr(ficha, depois)
    ficha["erro"] = "o gh recusou: %s" % ((feito.stderr or feito.stdout).strip()[:300] or "sem motivo")
    ficha["recusas"] = ficha.get("recusas", 0) + 1
    return "NÃO mesclada: " + ficha["erro"] if ficha["recusas"] >= TENTATIVAS else None


def fim_do_pedido(ficha, pr):
    fim = fim_da_pr(ficha, pr)
    if fim:
        return fim
    return juntar(ficha) if pr["mergeStateStatus"] == "CLEAN" else fim_da_espera(ficha, pr, crew.time.time())


def andar(arquivo):
    with open(arquivo, encoding="utf-8") as f:
        pedido = json.load(f)
    try:
        pr, ilegivel = ler(pedido), None
    except Fail as e:
        pr, ilegivel = None, e
    with trancado():
        ficha = crew.file_state(arquivo)
        if ficha != pedido:
            return
        try:
            if ilegivel:
                raise ilegivel
            fim = fim_do_pedido(ficha, pr)
        except Fail as e:
            if crew.time.time() - ficha["pedida"] < LIMITE_SEGUNDOS:
                raise
            fim = "saiu da fila depois de %d min sem confirmar o merge: %s. Confira se entrou antes de pedir de novo" % (LIMITE_SEGUNDOS // 60, e.error)
        if not fim:
            gravar(arquivo, ficha)
            return
        crew.tell_chief(crew.module("crew_conversa").chief_pane(), "[time] PR %s: %s." % (ficha["pr"], fim))
        os.remove(arquivo)


def rodada():
    erros = []
    try:
        arquivos = pedidos()
    except OSError as e:
        return str(e)
    for arquivo in arquivos:
        try:
            andar(arquivo)
        except Fail as e:
            erros.append(e.error)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            erros.append("pedido %s: %s: %s" % (os.path.basename(arquivo), type(e).__name__, e))
    return "; ".join(erros)


def alvo_de(texto):
    numero = re.fullmatch(r"#?(\d+)", texto.strip())
    return crew.module("crew_etapas").alvo_de("%s#%s" % (REPO_PADRAO, numero.group(1)) if numero else texto)


def conferir_pedido(ficha, sha):
    if not re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        raise Fail(PASSO, "dê o SHA inteiro (40 letras) do commit que você conferiu")
    pr = ler(ficha)
    fim = fim_da_pr(ficha, pr)
    if fim:
        raise Fail(PASSO, "%s: %s" % (ficha["pr"], fim))
    if pr.get("isDraft") and gh(ficha, "ready").returncode != 0:
        raise Fail(PASSO, "não consegui tirar %s do rascunho" % ficha["pr"])


def comando(a):
    if os.environ.get("CREW_AGENT_NAME"):
        raise Fail(PASSO, "quem junta PR é o chief; worker entrega o SHA e para")
    alvo = alvo_de(a.alvo)
    arquivo = caminho(alvo)
    if a.cancelar:
        with trancado():
            if not os.path.exists(arquivo):
                raise Fail(PASSO, "não há pedido de merge para %s" % alvo.chave)
            os.remove(arquivo)
        return dict(ok=True, pr=alvo.chave, cancelado=True)
    ficha = dict(pr=alvo.chave, slug=alvo.slug, numero=alvo.numero, head=a.sha, pedida=crew.time.time())
    conferir_pedido(ficha, a.sha)
    os.makedirs(pasta(), exist_ok=True)
    with trancado():
        gravar(arquivo, ficha)
    return dict(ok=True, pr=alvo.chave, head=a.sha, next="siga com o dono; o vigia junta quando tudo ficar verde e avisa",
                **crew.module("crew_avise").vigiar())


def registrar(sub):
    s = sub.add_parser(PASSO, help=AJUDA)
    s.add_argument("alvo", help="N (home-repo), <repo>#N ou <dono/repo>#N")
    s.add_argument("sha", nargs="?", help="o commit conferido, inteiro; se a branch mudar, não junta")
    s.add_argument("--cancelar", action="store_true", help="desiste de um pedido que ainda não foi juntado")
    s.set_defaults(fn=comando)
