import re

Fail = None
crew = None

SEGUE = {
    None: ("implement", "review"),
    "implement": ("review",),
    "review": ("fix", "prova"),
    "fix": ("fix", "prova"),
    "prova": ("prova", "fix-da-prova", "merge"),
    "fix-da-prova": ("fix-da-prova", "merge"),
    "merge": (),
}
FLUXO = "implement → review → fix → prova → fix-da-prova → merge (o fix e o fix-da-prova só quando a revisão ou a prova achou algo)"
NOME_DE_FIX = re.compile(r"^fix(?:[-_\d]|$)")
SO_O_PR = re.compile(r"^\s*#?(\d+)\s*$")


def uma():
    return crew.module("crew_uma_revisao")


def alvo_de(texto):
    achou = re.fullmatch(r"([\w.-]+(?:/[\w.-]+)?)#(\d+)", texto.strip())
    if not achou:
        raise Fail("etapa", "%r não é <repo>#N nem <dono/repo>#N" % texto)
    nome, numero = achou.group(1), int(achou.group(2))
    slug = nome if "/" in nome else uma().repositorio(crew.load("repos.json").get(nome, {}).get("remote"))
    if not slug:
        raise Fail("etapa", "o repo %r não está em repos.json com remote do GitHub" % nome)
    return uma().Alvo(slug.lower(), numero, "%s#%d" % (slug.lower(), numero))


def alvo_do_texto(texto, a):
    return uma().do_texto(getattr(a, "repo", None), texto)


def etapa_atual(alvo, entrada):
    if entrada.get("etapa"):
        return entrada["etapa"]
    return "review" if uma().revisao_no_github(alvo.slug, alvo.numero) is not None else None


def avancar(entrada, etapa, nome, achou=None):
    entrada.setdefault("historico", []).append({"etapa": etapa, "worker": nome, "antes": entrada.get("etapa"), "at": uma().agora(), "achou": achou})
    entrada["etapa"] = etapa


def desfazer(entrada, nome):
    historico = entrada.get("historico") or []
    if historico and historico[-1].get("worker") == nome:
        entrada["etapa"] = historico.pop()["antes"]
        if not historico:
            entrada.pop("historico", None)
        if not entrada["etapa"]:
            entrada.pop("etapa", None)


def dar_passo(alvo, vista, pedida, final, nome, achou=None):
    with uma().mudar_livro() as livro:
        entrada = livro.setdefault(alvo.chave, {})
        if entrada.get("etapa") != vista:
            final = conferir_passo(alvo, entrada, pedida)
        avancar(entrada, final, nome, achou)
    return entrada


def prova_achou(entrada):
    provas = [item for item in entrada.get("historico", []) if item["etapa"] == "prova"]
    return bool(provas and provas[-1].get("achou"))


def recusar_passo(alvo, atual, etapa):
    if etapa == "fix-da-prova" and atual == "prova":
        motivo = "a prova não achou nada, então não há fix-da-prova: o próximo passo é o merge direto"
    elif etapa == "merge":
        motivo = "o merge só vem depois da prova registrada (`crew.py etapa %s --marcar prova --limpa` ou `--achou \"...\"`)" % alvo.chave
    else:
        motivo = "depois de %s só vêm %s" % (atual or "nada", ", ".join(SEGUE[atual]) or "nada")
    raise Fail("etapa", "a PR %s está na etapa %s e o passo %s está fora de ordem: %s. Fluxo do dono: %s." % (alvo.chave, atual or "nenhuma", etapa, motivo, FLUXO))


def conferir_passo(alvo, entrada, etapa):
    atual = etapa_atual(alvo, entrada)
    if etapa == "fix" and atual in ("prova", "fix-da-prova"):
        etapa = "fix-da-prova"
    if etapa not in SEGUE[atual] or (etapa == "fix-da-prova" and atual == "prova" and not prova_achou(entrada)):
        recusar_passo(alvo, atual, etapa)
    return etapa


def desejada(a, tipo):
    if tipo == "review" or (tipo or "").startswith("review"):
        return "review"
    if getattr(a, "etapa", None) == "fix" or tipo == "fix":
        return "fix"
    if tipo == "merge":
        return "merge"
    return "fix?" if NOME_DE_FIX.match(getattr(a, "task", None) or "") else None


def escolher_alvo(a, texto, etapa):
    dado = getattr(a, "pr", None)
    alvos = alvo_do_texto(("PR #%s" % SO_O_PR.fullmatch(dado).group(1)) if dado and SO_O_PR.fullmatch(dado) else (dado or texto), a)
    if len(alvos) == 1:
        return alvos[0]
    if etapa == "fix?" or (etapa == "merge" and not alvos):
        return None
    raise Fail("etapa", "o spawn de %s precisa apontar uma PR só (--pr <N ou URL>); achei %d no pedido. O conserto vai na PR original, nunca numa PR nova" % (etapa, len(alvos)))


def instrucao_do_fix(alvo, ramo, etapa):
    return ("\n\n## Onde o conserto vai\n\nEste %s é da PR %s (branch `%s`). Dê push nessa branch, que já tem a PR: no seu worktree, "
            "`git fetch origin %s && git checkout -B %s origin/%s`, conserte e `git push origin %s`. NÃO abra PR nova. "
            "Quando terminar, o próximo passo é a verificação do chief, não outra revisão." % (etapa, alvo.chave, ramo, ramo, ramo, ramo, ramo))


def conferir_revisao(a, nome):
    livro = uma().ler_livro()
    for alvo in uma().do_campo(a):
        entrada = livro.get(alvo.chave, {})
        historico = entrada.get("historico") or [{}]
        reaberta = getattr(a, "da_fila", False) and historico[-1].get("worker") == nome
        if entrada.get("etapa") and not (entrada.get("worker") or reaberta or getattr(a, "outra_revisao_do_dono", None)):
            conferir_passo(alvo, entrada, "review")


def conferir(a, nome, pedido):
    tipo = a.type or crew.load("model_routing.json").get("default")
    etapa = desejada(a, tipo)
    if etapa is None:
        return pedido
    texto = "\n".join([pedido or "", getattr(a, "done", None) or "", *(a.context or [])])
    if etapa == "review":
        conferir_revisao(a, nome)
        return pedido
    alvo = escolher_alvo(a, texto, etapa)
    if alvo is None:
        return pedido
    livro = uma().ler_livro()
    entrada = livro.get(alvo.chave, {})
    if etapa == "fix?" and etapa_atual(alvo, entrada) is None:
        return pedido
    etapa = "fix" if etapa == "fix?" else etapa
    historico = entrada.get("historico") or [{}]
    if getattr(a, "da_fila", False) and historico[-1].get("worker") == nome:
        return pedido
    final = conferir_passo(alvo, entrada, etapa)
    if getattr(a, "dry_run", False):
        return pedido
    ramo = uma().chamar_gh(["repos/%s/pulls/%d" % (alvo.slug, alvo.numero), "--jq", ".head.ref"]).strip() if etapa == "fix" else None
    dar_passo(alvo, entrada.get("etapa"), etapa, final, nome)
    a.reserva_de_revisao = sorted({*getattr(a, "reserva_de_revisao", []), alvo.chave})
    return pedido + instrucao_do_fix(alvo, ramo, final) if ramo else pedido


def comando(a):
    alvo = alvo_de(a.alvo)
    entrada = uma().ler_livro().get(alvo.chave, {})
    if a.marcar:
        entrada = marcar(a, alvo, entrada)
    atual = etapa_atual(alvo, entrada)
    return {"ok": True, "pr": alvo.chave, "etapa": atual, "proximos": list(SEGUE[atual]), "historico": entrada.get("historico", [])}


def marcar(a, alvo, entrada):
    achou = (a.achou or "").strip() or None
    if a.marcar == "prova" and not (achou or a.limpa):
        raise Fail("etapa", "marcar a prova pede o resultado dela: --achou \"o que a prova achou\" ou --limpa")
    conferir_passo(alvo, entrada, a.marcar)
    return dar_passo(alvo, entrada.get("etapa"), a.marcar, a.marcar, "chief", achou)


def registrar(sub):
    s = sub.add_parser("etapa", help="em que etapa do fluxo a PR está (implement, review, fix, prova, fix-da-prova, merge) e o que pode vir depois")
    s.add_argument("alvo", help="<repo>#N ou <dono/repo>#N")
    s.add_argument("--marcar", choices=["implement", "prova", "merge"], help="registra a etapa que o chief acabou de cumprir; a ordem é conferida")
    s.add_argument("--achou", help="com --marcar prova: o que a prova achou (só então existe fix-da-prova)")
    s.add_argument("--limpa", action="store_true", help="com --marcar prova: a prova não achou nada")
    s.set_defaults(fn=lambda a: crew.module("crew_etapas").comando(a))
