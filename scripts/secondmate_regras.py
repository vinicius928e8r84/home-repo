import re

from scripts import crew_prs
from scripts.freios import registro_da_pr as registro
from scripts.freios.github_api import QUEM_REGISTRA
from scripts.freios.registro_texto import linhas_do_corpo, linhas_que_valem, trecho_da_secao

CAMPOS = "number,title,state,isDraft,mergeable,baseRefName,headRefOid,body,author,comments,reviews,statusCheckRollup,files"
NUNCA_MESCLAR = {
    ("PerpetualMiner", 637): "o dono disse para nunca mesclar a PerpetualMiner #637",
    ("PerpetualMiner", 380): "o dono disse para nunca mesclar a PerpetualMiner #380",
}
EXIGIDO_NA_PROVA = {
    "cloakbrowser-perfis": ("LIC_OFF=1", "a PR toca algo além de .github/, README, docs/ e testes (ou a lista de arquivos não veio), e a Prova real da CloakBrowser só vale rodada com LIC_OFF=1 e o "
                                         "navegador oficial baixado na hora, mas nenhuma linha dela diz, sem negar, que rodou com LIC_OFF=1"),
}
DISPENSADOS = re.compile(r"^(\.github|docs)/|(^|/)README[^/]*$")
DE_TESTE = re.compile(r"(^|/)(tests?|__tests__)/|(^|/)test_[^/]*$|_test\.py$|\.(test|spec)\.[cm]?[jt]sx?$")
NEGACOES = {"não", "nao", "sem", "nem", "nunca"}
ACOES = {
    "nunca": "nada: fica fora dos merges",
    "fechada": "nada: a PR não está aberta",
    "rascunho": "nada: rascunho",
    "conflito": "avise o chief: conflito com a base",
    "outra base": "nada: espere a PR de baixo entrar e a base desta passar para a principal",
    "espera CI": "espere o CI",
    "CI falhou": "avise o chief: o CI falhou",
    "revisão reprovou": "avise o chief: a revisão do head não foi CLEAN",
    "precisa de revisão": "abra um worker de revisão",
    "sem atenção": "avise o chief: o corpo não diz a atenção",
    "precisa de prova": "ponha no próximo lote de prova",
    "Registro vermelho": "rode de novo, uma vez só, a execução vermelha do Registro da PR (gh run rerun) e espere",
    "Registro velho": "rode secondmates.py mesclar: ele roda de novo um só run vermelho antigo do Registro da PR, espera e tenta de novo",
    "mesclar": "mescle com secondmates.py mesclar",
}
COM_WORKER = ("precisa de revisão", "precisa de prova")


def registros(pr):
    itens = [(c.get("createdAt") or "", c.get("body") or "") for c in pr.get("comments") or [] if c.get("authorAssociation") in QUEM_REGISTRA]
    itens += [(r.get("submittedAt") or "", r.get("body") or "") for r in pr.get("reviews") or [] if r.get("authorAssociation") in QUEM_REGISTRA]
    return [corpo for _, corpo in sorted(itens, key=lambda item: item[0])]


def mais_novos(rollup):
    ultimo = {}
    for c in rollup:
        nome, quando = c.get("name") or c.get("context") or "", c.get("startedAt") or ""
        ultimo[nome] = max(ultimo.get(nome, ""), quando)
    return [c for c in rollup if (c.get("startedAt") or "") == ultimo[c.get("name") or c.get("context") or ""]]


def checks(pr):
    vistos = [(c.get("name") or c.get("context") or "", crew_prs.veredito_do_check(c)) for c in mais_novos(pr.get("statusCheckRollup") or [])]
    outros = [(nome, v) for nome, v in vistos if nome != crew_prs.REGISTRO]
    do_registro = [v for nome, v in vistos if nome == crew_prs.REGISTRO]
    return outros, do_registro


def falta_do_ci(outros):
    if not outros:
        return "espera CI", "a PR ainda não tem checks"
    rodando = [nome for nome, v in outros if v == "rodando"]
    if rodando:
        return "espera CI", "checks rodando: " + ", ".join(sorted(set(rodando)))
    falhos = [nome for nome, v in outros if v == "falhou"]
    if falhos:
        return "CI falhou", "checks vermelhos: " + ", ".join(sorted(set(falhos)))
    return None


def atencao(pr, regs):
    do_corpo, falta = registro.atencao_de([linha.texto for linha in linhas_que_valem(pr.get("body") or "")])
    vista = registro.maior_atencao(do_corpo, registro.risco_do_revisor(regs, pr["headRefOid"]))
    return vista, None if vista else falta


def falta_da_revisao(pr, regs):
    head = pr["headRefOid"]
    reprovou = registro.veredito_que_reprova(registro.com_veredito(regs), head)
    if reprovou:
        return "revisão reprovou", "o registro de revisão do head %s diz %s" % (head, reprovou)
    falta = registro.falta_da_revisao(regs, head, (pr.get("author") or {}).get("login"))
    return ("precisa de revisão", falta) if falta else None


def toca_o_motor(pr):
    arquivos = pr.get("files")
    if arquivos is None:
        return True
    return any(not DISPENSADOS.search(a["path"]) and not DE_TESTE.search(a["path"]) for a in arquivos)


def afirma(linha, exigido):
    for achado in re.finditer(re.escape(exigido) + r"(?!\d)", linha):
        perto = re.findall(r"[^\s-]+", linha[:achado.start()])[-8:] + re.findall(r"[^\s-]+", linha[achado.end():])[:3]
        if not NEGACOES & {palavra.strip("`*_()[],.;:!?\"'").lower() for palavra in perto}:
            return True
    return False


def falta_exigida_na_prova(repo, pr):
    exigido = EXIGIDO_NA_PROVA.get(repo)
    if not exigido or not toca_o_motor(pr):
        return None
    trecho = trecho_da_secao(linhas_do_corpo(pr.get("body") or ""), registro.SECAO_DA_PROVA) or []
    return None if any(afirma(linha.crua, exigido[0]) for linha in trecho) else exigido[1]


def falta_da_prova(repo, pr):
    corpo = pr.get("body") or ""
    falta = registro.falta_da_prova(corpo, pr["headRefOid"]) or falta_exigida_na_prova(repo, pr)
    return ("precisa de prova", falta) if falta else None


def run_de(check):
    achado = re.search(r"/actions/runs/(\d+)", check.get("detailsUrl") or "")
    return achado.group(1) if achado else None


def do_registro(pr):
    runs = [c for c in pr.get("statusCheckRollup") or [] if (c.get("name") or c.get("context")) == crew_prs.REGISTRO]
    return sorted(runs, key=lambda c: c.get("startedAt") or "")


def rerun_do_registro(pr):
    runs = do_registro(pr)
    vereditos = [crew_prs.veredito_do_check(c) for c in runs]
    if "rodando" in vereditos or not vereditos or vereditos[-1] != "ok" or "falhou" not in vereditos:
        return None
    vermelhos = [c for c, v in zip(runs, vereditos) if v == "falhou"]
    return dict(run=run_de(vermelhos[-1]), vermelhos=len(vermelhos))


def falta_de_registro_velho(pr):
    if "rodando" in [crew_prs.veredito_do_check(c) for c in do_registro(pr)]:
        return "espera CI", "um run do Registro da PR está rodando"
    velho = rerun_do_registro(pr)
    if not velho:
        return None
    return "Registro velho", "o Registro da PR mais novo está verde, mas %d run(s) mais antigo(s) seguem vermelhos e o GitHub bloqueia o merge" % velho["vermelhos"]


def falta_do_registro(do_registro):
    if do_registro and all(v == "ok" for v in do_registro):
        return None
    if "rodando" in do_registro:
        return "espera CI", "o check Registro da PR está rodando"
    return "Registro vermelho", "o check Registro da PR não está verde no head (%s)" % (", ".join(do_registro) or "não rodou")


def fora_do_merge(repo, pr, base):
    if (repo, pr["number"]) in NUNCA_MESCLAR:
        return "nunca", NUNCA_MESCLAR[(repo, pr["number"])], None
    if pr.get("state") != "OPEN":
        return "fechada", "a PR está %s" % pr.get("state"), None
    if pr.get("isDraft"):
        return "rascunho", "a PR é rascunho", None
    if pr.get("mergeable") == "CONFLICTING":
        return "conflito", "a PR tem conflito com a base", None
    if pr.get("baseRefName", base) != base:
        return "outra base", "a PR aponta para %s, não para %s" % (pr.get("baseRefName"), base), None
    return None


def primeira_falta(repo, pr, base):
    fora = fora_do_merge(repo, pr, base)
    if fora:
        return fora
    outros, do_registro = checks(pr)
    regs = registros(pr)
    vista, sem_atencao = atencao(pr, regs)
    for falta in (falta_do_ci(outros), falta_da_revisao(pr, regs)):
        if falta:
            return falta + (vista,)
    if not vista:
        return "sem atenção", sem_atencao, None
    for falta in (vista == "ALTA" and falta_da_prova(repo, pr), falta_do_registro(do_registro), falta_de_registro_velho(pr)):
        if falta:
            return falta + (vista,)
    return "mesclar", None, vista


def slug(remote):
    achado = re.search(r"github\.com[/:]([^/]+/[^/]+?)(?:\.git)?/?$", remote or "")
    return achado.group(1) if achado else None


def comando(pr, repositorio):
    return ["gh", "pr", "merge", str(pr["number"]), "--merge", "--match-head-commit", pr["headRefOid"], "--repo", repositorio]


def decidir(repo, pr, repositorio, base="main"):
    passo, motivo, vista = primeira_falta(repo, pr, base)
    pode = passo == "mesclar"
    velho = rerun_do_registro(pr) if passo == "Registro velho" else None
    return dict(repo=repo, number=pr["number"], head=pr.get("headRefOid"), atencao=vista, pode=pode, passo=passo, motivo=motivo,
                comando=comando(pr, repositorio) if pode else None, rerun=velho and velho["run"])


def situacao(repo, pr, workers_da_pr, base="main"):
    decisao = decidir(repo, pr, "", base)
    acao = ACOES[decisao["passo"]]
    if decisao["passo"] in COM_WORKER and workers_da_pr:
        acao = "espere o worker aberto: " + ", ".join(workers_da_pr)
    return dict(number=pr["number"], title=pr.get("title", ""), head=pr.get("headRefOid"), atencao=decisao["atencao"], passo=decisao["passo"],
                motivo=decisao["motivo"], acao=acao)
