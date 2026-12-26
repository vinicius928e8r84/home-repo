import contextlib
import io
import json
import os
import re
import types

Fail = None
crew = None

ENSAIO = "CREW_VIGIA_DO_ENSAIO"
RESUMO_MINUTOS = 30
TITULO_MAXIMO = 80
RESPOSTA_MAXIMA = 1500
ACORDAM = {
    "erro": {"spawn_failed", "never_started", "not_pi", "gone"},
    "parado": {"stalled"},
    "parou": {"stopped"},
    "máquina muda": {"maquina_muda"},
    "máquina de volta": {"maquina_voltou", "maquina_reiniciada"},
    "pedido": {"decision_needed", "question_for_chief"},
    "resposta do firstmate": {"firstmate_reply"},
    "PR pronta para revisão": {"pr_ready_review"},
    "Revisão automática": {"revisao_auto"},
    "PR pronta para merge": {"pr_ready_merge"},
    "Rascunho que passou nas conferências": {"rascunhos_prontos"},
    "branch mesclada": {"merged"},
    "Tarefa esperando Folga": {"fila_espera"},
    "Retomada sem sucesso": {"retomada_esgotada"},
    "ATRASO NO LEAD": {"atraso_no_lead"},
    "handoff": {"handoff"},
    "modelo trocado": {"modelo_trocado"},
    "PR em conflito": {"pr_conflito"},
    "checkout do home-repo parado": {"autopull_falhou"},
    "MAIN VERMELHA": {"main_vermelha"},
    "main verde de novo": {"main_verde"},
    "código sem PR": {"codigo_sem_pr"},
    "PR órfã": {"pr_orfa"},
}
SEM_PR = "relatório sem PR"
TIPOS_SEM_PR = {"review", "research", "prova", "prototype"}
TEXTOS = {
    "gone": "o painel fechou",
    "spawn_failed": "não conseguiu abrir",
    "never_started": "o painel abriu mas o Pi nunca começou (0 turnos)",
    "merged": "a branch entrou na base",
    "report_written": "escreveu o relatório e não tem PR",
    "codigo_sem_pr": "tem commit na branch há mais de 30 min, está parado e não abriu PR",
}
RESUMO = {
    "turn_ended": ("turno", "turnos"),
    "spawned": ("worker aberto", "workers abertos"),
    "closed": ("worker fechado", "workers fechados"),
    "told": ("recado", "recados"),
    "decision_answered": ("decisão respondida", "decisões respondidas"),
    "report_written": ("relatório de worker com PR ou de revisão de PR", "relatórios de worker com PR ou de revisão de PR"),
}
TEXTOS_COM_DADOS = {
    "stalled": lambda e: "%s: %s" % (e["worker"], "não progride: a tela e os commits não mudam há tempo demais" if not e.get("sem_relatorio") else
                                     "encerrou a vez há mais de %d min sem relatório, sem PR e sem pergunta aberta; %s" % (
                                         e["minutes"], "sua última ordem: «%s»" % e["ordem"] if e.get("ordem") else "nenhuma ordem sua depois da abertura")),
    "revisao_auto": lambda e: "%s: %s" % (e["worker"], e["resultado"]),
    "fila_espera": lambda e: "%s: espera na Fila há %d min (%s)" % (e["worker"], e.get("minutos", 0), e.get("motivo")),
    "stopped": lambda e: "%s: parou, causa: %s" % (e["worker"], e.get("cause")),
    "retomada_esgotada": lambda e: "%s: a Retomada automática não funcionou depois de %d tentativas (causa: %s)" % (
        e["worker"], e.get("tentativas", 0), e.get("causa")),
    "handoff": lambda e: e["worker"],
    "rascunhos_prontos": lambda e: "%s, %d: %s" % (e["repo"], e["quantos"], e["texto"]),
    "modelo_trocado": lambda e: "%s: passa a usar %s; estava em %s, que o dono proibiu" % (e["worker"], e["agora"], e["antes"]),
    "pr_conflito": lambda e: "%d PRs em conflito precisam de LLM ou de decisão: %s" % (
        len(e["prs"]), "; ".join("%s#%s (%s)" % (p["repo"], p["pr"], ", ".join(p["arquivos"])) for p in e["prs"])),
    "main_vermelha": lambda e: "o Freios da main falhou em \"%s\" (primeiro teste que falhou: %s): %s" % (
        e.get("titulo"), e.get("teste") or "não achei no log", e.get("url")),
    "main_verde": lambda e: "o Freios da main voltou a passar: %s" % e.get("url"),
    "pr_orfa": lambda e: "%s#%s «%s» está aberta há mais de 2 h sem worker vivo (último veredito: %s)" % (
        e.get("repo"), e.get("number"), e.get("title"), e.get("estado")),
    "autopull_falhou": lambda e: "o git pull automático não conseguiu avançar o checkout (%s); resolva à mão" % e.get("motivo"),
}
PEDIDOS = {"decision_needed", "question_for_chief"}
PRS_PRONTAS = {"pr_ready_review", "pr_ready_merge"}


def arquivo(nome):
    return os.path.join(crew.STATE, nome)


def pediu_sem_pr(meta):
    return meta.get("type") in TIPOS_SEM_PR


def sem_pr_esperada():
    sem_pr = {m["name"] for m in crew.workers(True) if pediu_sem_pr(m) or (m.get("type") == "review" and re.search(r"#\d+", m.get("done_when", "")))}
    return crew.module("crew_prs").com_pr() | sem_pr


def ciclo_de_vida(eventos):
    ultimo = {}
    for evento in eventos:
        if evento and evento["kind"] in ("spawned", "closed"):
            ultimo[evento["worker"]] = evento
    return ultimo


def pr_encerrada(evento):
    viva = crew.module("crew_prs").viva(evento.get("repo"), evento.get("number"))
    if viva:
        return viva["state"] != "OPEN" or viva["head"] != evento.get("head")
    prs = crew.file_state(arquivo("prs.json")).get("prs", {})
    achada = [p for p in prs.get(evento.get("repo"), []) if p["number"] == evento.get("number")]
    return bool(achada) and (achada[0]["state"] != "OPEN" or achada[0]["head"] != evento.get("head"))


def lembretes_do_chief(_item):
    acorda = crew.module("crew_acorda")
    return acorda.perguntas_no_relatorio() | acorda.esperando_o_chief()


LEMBRETES = {"lembrete": lembretes_do_chief, "prazo": lambda item: crew.module("crew_prazos").itens({item})}

PASSOU = {
    "main_verde": lambda _: bool(crew.file_state(arquivo("main_vermelha.json")).get("vermelha")),
    "fila_espera": lambda e: crew.module("crew_registro").saiu_da_fila(e["worker"]),
}


def obsoleto(evento, ciclo):
    tipo, fechado = evento["kind"], ciclo.get(evento["worker"], {})
    if tipo in LEMBRETES:
        return evento["item"] not in LEMBRETES[tipo](evento["item"])
    if tipo in ("merged", "report_written", "handoff"):
        return fechado.get("kind") == "closed"
    if tipo in PRS_PRONTAS | {"pr_orfa"}:
        return (tipo != "pr_orfa" and fechado.get("kind") == "closed" and bool(fechado.get("merged"))) or pr_encerrada(evento)
    if tipo in PASSOU:
        return PASSOU[tipo](evento)
    if tipo == "stopped":
        return not evento.get("maquina") and evento.get("cause") in crew.module("crew_retomada_auto").SEM_AVISO_NA_HORA
    if tipo == "atraso_no_lead":
        return not crew.module("crew_atraso").aberta(evento.get("number"))
    if tipo in PEDIDOS:
        return crew.decisions().get(evento.get("id"), {}).get("status", "open") != "open"
    return False


def branch_tem_pr(nome):
    meta = next((m for m in crew.workers(True) if m["name"] == nome), None)
    return bool(meta) and crew.module("crew_orfas").tem_pr_na_branch(meta)


def motivo(evento, sem_pr, ciclo):
    if evento["kind"] in {"spawn_failed", "gone", "stopped", "never_started"} and evento["worker"].startswith("home-auto-r"):
        if evento["worker"] in crew.file_state(crew.module("crew_revisor_auto").arquivo()).get("tentadas", []):
            return None
    if obsoleto(evento, ciclo):
        return None
    for nome, tipos in ACORDAM.items():
        if evento["kind"] in tipos:
            return nome
    if evento["kind"] == "report_written" and evento["worker"] not in sem_pr and not branch_tem_pr(evento["worker"]):
        return SEM_PR
    return None


def titulo(evento):
    pergunta = evento.get("question") or crew.decisions().get(evento.get("id"), {}).get("question") or ""
    pergunta = " ".join(pergunta.split())
    return pergunta if len(pergunta) <= TITULO_MAXIMO else pergunta[: TITULO_MAXIMO - 1] + "…"


def texto_do_pedido(evento):
    numero = evento.get("id") or ""
    if numero.startswith("P"):
        return "%s pergunta ao chief: %s «%s»" % (evento["worker"], numero, titulo(evento))
    return "%s precisa de uma decisão: %s «%s»" % (evento["worker"], numero, titulo(evento))


def texto(evento):
    tipo = evento["kind"]
    if tipo == "not_pi":
        return "%s: o agente do painel agora é %s, não Pi (o restore do Herdr reabriu o painel; o contexto do worker se perdeu)" % (
            evento["worker"], evento.get("agent"))
    if tipo in ("decision_needed", "question_for_chief"):
        return texto_do_pedido(evento)
    if tipo == "firstmate_reply":
        return "respondeu à nota «%s»: %s" % (" ".join(evento.get("note", "").split())[:TITULO_MAXIMO], " ".join(evento.get("reply", "").split())[:RESPOSTA_MAXIMA])
    if tipo in TEXTOS_COM_DADOS:
        return TEXTOS_COM_DADOS[tipo](evento)
    if tipo.startswith("pr_ready") or tipo == "atraso_no_lead":
        return "%s#%s «%s» (%s)" % (evento.get("repo"), evento.get("number"), evento.get("title"), evento["worker"])
    return crew.module("crew_maquinas").texto(evento) if tipo.startswith("maquina_") else "%s: %s" % (evento["worker"], TEXTOS.get(tipo, tipo))


PREFIXO = "[time] aviso automático: "


def aviso(evento, mensagem):
    dados = {k: evento[k] for k in ("kind", "worker", "repo", "number", "head", "cause", "maquina", "item") if k in evento}
    if evento["kind"] in PEDIDOS and evento.get("id"):
        dados["pedido"] = [evento["id"][0], evento["id"][1:]]
    return dict(dados, texto=mensagem)


def agrupar(eventos, sem_pr, ciclo, caixa=False):
    grupos, avisos = {}, []
    for evento in eventos:
        nome = motivo(evento, sem_pr, ciclo)
        if nome and (item := texto(evento)) not in grupos.get(nome, []):
            dados = aviso(evento, item)
            if nome in grupos:
                dados["motivo"] = nome
            else:
                dados["texto"] = nome + ": " + item
            avisos.append(dados)
            grupos.setdefault(nome, []).append(item)
    if caixa:
        return avisos
    return ["%s: %s" % (nome, "; ".join(lista)) for nome, lista in grupos.items()]


def avisar(chief, linhas):
    try:
        corpo = json.dumps(linhas, ensure_ascii=False) if isinstance(linhas[0], dict) else " | ".join(linhas)
        crew.tell_chief(chief, PREFIXO + corpo)
    except OSError as e:
        print(json.dumps(dict(ok=False, step="notify", error=str(e))), flush=True)
        return False
    return True


def chave(e):
    if e.get("pedido"):
        e["id"] = "".join(e["pedido"])
        return e["id"]
    if e["kind"] in PRS_PRONTAS | {"pr_orfa"}:
        return e["repo"], e["number"], e.get("head")
    return e["worker"], e.get("item", e["kind"])


def juntar(antes, e):
    if not antes:
        return e
    acorda = not all(map(crew.module("crew_rotina").pode_esperar, (antes, e)))
    return dict(antes if e.get("lembrete") else e, acorda=acorda)


def entregar(linhas):
    ciclo = ciclo_de_vida(crew.read_events())
    itens = {}
    for i, linha in enumerate(linhas):
        if not linha.startswith(PREFIXO + "[{"):
            itens[i] = linha.rstrip("\r\n")
            continue
        for e in json.loads(linha[len(PREFIXO):]):
            k = chave(e)
            if not obsoleto(e, ciclo):
                itens[k] = juntar(itens.get(k), e)
    prs = [k for k in itens if isinstance(k, tuple) and len(k) == 3]
    for k, e in list(itens.items()):
        if isinstance(k, str):
            pares = [p for p in prs if re.search(r"#%s\b" % p[1], e["texto"]) and (
                itens[p]["worker"] == e["worker"] or "%s#%s" % p[:2] in e["texto"])]
            if len(pares) == 1:
                itens[pares[0]]["texto"] += " | " + itens.pop(k)["texto"]
                itens[pares[0]]["com_pedido"] = True
    return crew.module("crew_rotina").montar(list(itens.values()), formatar)


def formatar(e):
    return PREFIXO + (e["motivo"] + ": " if "motivo" in e else "") + e["texto"]


def contar(eventos, sem_pr, ciclo):
    contas = {}
    for evento in eventos:
        if evento["kind"] in RESUMO and not motivo(evento, sem_pr, ciclo):
            contas[evento["kind"]] = contas.get(evento["kind"], 0) + 1
    return ", ".join("%d %s" % (n, RESUMO[tipo][n != 1]) for tipo, n in contas.items())


def hora(segundos):
    return crew.datetime.datetime.fromtimestamp(segundos).strftime("%H:%M")


def guardar(chief, linha):
    with open(arquivo("resumo.md"), "a", encoding="utf-8") as f:
        f.write(linha + "\n")
    try:
        crew.tell_chief(chief, "[resumo] " + linha.lstrip("- "))
    except OSError as e:
        print(json.dumps(dict(ok=False, step="resumo", error=str(e))), flush=True)


def resumir(chief, eventos, minutos, sem_pr):
    caminho = arquivo("resumo.json")
    visto = crew.file_state(caminho)
    agora = crew.time.time()
    if visto.get("n", len(eventos) + 1) > len(eventos):
        visto = dict(n=len(eventos), t=agora)
    elif agora - visto.get("t", agora) >= minutos * 60:
        contas = contar([e for e in eventos[visto["n"]:] if e], sem_pr, ciclo_de_vida(eventos))
        if contas:
            guardar(chief, "- %s–%s: %s" % (hora(visto["t"]), hora(agora), contas))
        visto = dict(n=len(eventos), t=agora)
    crew.write_text(caminho, json.dumps(visto))


def fechar(nome, force=False):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            crew.cmd_close(types.SimpleNamespace(name=nome, force=force))
    except crew.Fail as e:
        print(json.dumps(dict(ok=False, step="close", worker=nome, error=e.error)), flush=True)


def mesclado_com_relatorio(meta):
    visto = crew.file_state(os.path.join(crew.STATE, meta["name"], "watch.json"))
    return visto.get("report") and visto.get("merged") and visto.get("state") != "working"


def fechar_mesclados():
    com_pergunta = {d["worker"] for d in crew.module("crew_prazos").perguntas_do_dono()}
    prontos = [meta for meta in crew.workers() if meta["name"] not in com_pergunta and mesclado_com_relatorio(meta)]
    if not prontos:
        return
    dono = crew.module("crew_dono")
    abertas = [d for d in crew.decisions().values() if d.get("status") == "open"]
    paginas = dono.paginas_esperando(" ".join("%s %s" % (d["question"], d.get("recommend") or "") for d in abertas))
    for meta in prontos:
        if not dono.tem_pagina(meta["worktree"], paginas):
            fechar(meta["name"])


def avisar_erro(passo, erro):
    if erro:
        print(json.dumps(dict(ok=False, step=passo, error=erro)), flush=True)


def andar_a_fila():
    try:
        crew.module("crew_fila").rodada()
    except crew.Fail as e:
        print(json.dumps(dict(ok=False, step="fila", error=e.error)), flush=True)


def vigiar_main():
    try:
        crew.module("crew_main_vermelha").rodada()
    except crew.Fail as e:
        print(json.dumps(dict(ok=False, step="main_vermelha", error=e.error)), flush=True)


def autoatualizar():
    feito = crew.module("crew_autoatualiza").rodada() or {}
    avisar_erro("autoatualiza", "; ".join(feito.get("erros", [])))


def rodada_da_maquina():
    avisar_erro("recursos", crew.module("crew_recursos").refresh())
    andar_a_fila()
    avisar_erro("retomada", crew.module("crew_retomada_auto").rodada())
    fechar_mesclados()
    avisar_erro("empurrar", crew.module("crew_empurrar").rodada())
    avisar_erro("gc", crew.module("crew_gc").refresh())


def no_ensaio():
    return bool(os.environ.get(ENSAIO) and os.environ.get("CREW_STATE_DIR"))


def avisar_eventos(chief, minutos):
    eventos = crew.read_events()
    avisados = crew.notice_cursor(len(eventos))
    sem_pr = sem_pr_esperada()
    novos = crew.module("secondmate_vigia").para_o_chief([e for e in eventos[avisados:] if e])
    linhas = agrupar(novos, sem_pr, ciclo_de_vida(eventos), caixa=True)
    if linhas and not avisar(chief, linhas):
        return None
    crew.write_text(crew.NOTIFIED, str(len(eventos)))
    resumir(chief, eventos, minutos, sem_pr)
    return eventos


def rodada(chief, minutos=RESUMO_MINUTOS):
    if no_ensaio():
        avisar_eventos(chief, minutos)
        return
    crew.module("crew_busca").lavish()
    if crew.module("crew_empurrar").destino():
        rodada_da_maquina()
        return
    crew.module("crew_revisor_auto").concluir()
    crew.module("crew_prs").refresh()
    crew.module("crew_atraso").refresh()
    crew.module("crew_frentes").refresh()
    crew.module("crew_cota").refresh()
    avisar_erro("recursos", crew.module("crew_recursos").refresh())
    avisar_erro("maquinas", crew.module("crew_maquinas").rodada())
    avisar_erro("handoff", crew.module("crew_handoff").rodada())
    avisar_erro("mesa", crew.module("crew_mesa").rodada(chief))
    andar_a_fila()
    crew.module("crew_orfas").rodada()
    avisar_erro("retomada", crew.module("crew_retomada_auto").rodada())
    fechar_mesclados()
    avisar_erro("gc", crew.module("crew_gc").refresh())
    avisar_erro("ciclo", crew.module("crew_ciclo").rodada())
    autoatualizar()
    vigiar_main()
    secondmates = crew.module("secondmate_vigia")
    try:
        feito = secondmates.rodada()
        if not feito.get("ok"):
            raise crew.Fail("secondmates", json.dumps(feito.get("falhas"), ensure_ascii=False))
    except (crew.Fail, OSError, ValueError) as e:
        print(json.dumps(dict(ok=False, step="secondmates", error=getattr(e, "error", str(e))), ensure_ascii=False), flush=True)
    eventos = avisar_eventos(chief, minutos)
    if eventos is None:
        return
    avisar_erro("avise", crew.module("crew_avise").rodada())
    avisar_erro("mesclar", crew.module("crew_mesclar").rodada())
    crew.module("crew_acorda").rodada(chief, eventos, ciclo_de_vida(eventos))
    avisar_erro("prazos", crew.module("crew_prazos").rodada(chief))
