import hashlib
import json
import os

Fail = None
crew = None

TIPO = "secondmate"
PROJETOS = ("cloakbrowser-perfis", "Nova-AI", "PerpetualMiner")
DO_SECONDMATE = {"report_written", "pr_ready_review", "pr_ready_merge", "merged"}
PRS_AVISADAS = {"pr_ready_review": "pronta para revisão", "pr_ready_merge": "pronta para merge"}
MAXIMO_POR_AVISO = 6


def pasta():
    return os.path.join(crew.STATE, "_secondmates")


def arquivo_dos_vistos():
    return os.path.join(pasta(), "vistos.json")


def de_cada_projeto():
    achados = {}
    for meta in crew.workers():
        if meta.get("type") == TIPO and meta.get("pane") and not meta.get("error"):
            achados.setdefault(meta["repo"], []).append(meta)
    return {repo: max(metas, key=lambda meta: meta.get("started", "")) for repo, metas in achados.items()}


def ativos():
    return {repo: meta for repo, meta in de_cada_projeto().items() if crew.worker_state(meta) != "gone"}


def para_o_chief(eventos):
    repos = set(ativos())
    if not repos:
        return eventos
    repo_de = {meta["name"]: meta["repo"] for meta in crew.workers(True)}
    return [evento for evento in eventos
            if not (evento["kind"] in DO_SECONDMATE and (evento.get("repo") or repo_de.get(evento["worker"])) in repos)]


def assinatura(caminho):
    try:
        with open(caminho, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except OSError:
        return None


def relatorios(vistos):
    achados = []
    for meta in crew.workers(True):
        if meta.get("type") == TIPO or meta["repo"] not in PROJETOS:
            continue
        atual = assinatura(meta["report"])
        if atual and vistos.get(meta["name"]) != atual:
            achados.append((meta["repo"], meta["name"], atual, "relatório %s de %s: %s" % (
                "novo" if meta["name"] not in vistos else "alterado", meta["name"], meta["report"])))
    return achados


def prs_avisadas(eventos, desde):
    achados = []
    for evento in eventos[desde:]:
        if evento and evento.get("kind") in PRS_AVISADAS and evento.get("repo") in PROJETOS:
            texto = "PR #%s %s no head %s (%s)" % (evento.get("number"), PRS_AVISADAS[evento["kind"]], (evento.get("head") or "")[:12], evento.get("title", ""))
            achados.append((evento["repo"], None, None, texto))
    return achados


def linha(textos):
    mostrados = textos[:MAXIMO_POR_AVISO]
    resto = len(textos) - len(mostrados)
    return "[vigia] " + " | ".join(mostrados) + (" | e mais %d (veja `secondmates.py prs`)" % resto if resto else "")


def acordar(meta, textos):
    try:
        crew.send("vigia", meta["pane"], linha(textos))
    except Fail as e:
        return e.error
    crew.emit("secondmate_acordado", meta["name"], itens=len(textos))
    return None


def entregar(achados, vistos, secondmates):
    por_repo = {}
    for repo, nome, atual, texto in achados:
        por_repo.setdefault(repo, []).append((nome, atual, texto))
    acordados, falhas = [], []
    for repo, itens in por_repo.items():
        meta = secondmates.get(repo)
        erro = meta and acordar(meta, [texto for _, _, texto in itens])
        if erro:
            falhas.append(dict(worker=meta["name"], error=erro))
            continue
        if meta:
            acordados.append(meta["name"])
        vistos.update({nome: atual for nome, atual, _ in itens if nome})
    return acordados, falhas


def rodada():
    os.makedirs(pasta(), exist_ok=True)
    with open(os.path.join(pasta(), "vigia.lock"), "a+b") as trava:
        if not crew.module("crew_fila").tentar_travar(trava):
            return dict(ok=True, ocupado=True)
        return rodada_travada()


def rodada_travada():
    salvo = crew.file_state(arquivo_dos_vistos())
    vistos = salvo.get("relatorios", {})
    eventos = crew.read_events()
    if not salvo:
        vistos = {nome: atual for _, nome, atual, _ in relatorios({})}
        achados = []
    else:
        achados = relatorios(vistos) + prs_avisadas(eventos, min(salvo.get("eventos", len(eventos)), len(eventos)))
    acordados, falhas = entregar(achados, vistos, ativos()) if achados else ([], [])
    crew.write_text(arquivo_dos_vistos(), json.dumps(dict(relatorios=vistos, eventos=len(eventos)), ensure_ascii=False))
    return dict(ok=not falhas, novos=len(achados), acordados=acordados, **(dict(falhas=falhas) if falhas else {}))
