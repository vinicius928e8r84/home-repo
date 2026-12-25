Fail = None
crew = None

FALTA = "sem leitura das Frentes ainda: o Vigia as lê do GitHub a cada 10 min"


def frentes():
    return crew.module("crew_frentes")


def tarefas_abertas():
    abertas = [dict(nome=m["name"], repo=m["repo"], frente=m.get("frente"), fila=None) for m in crew.workers()]
    for tarefa in crew.module("crew_registro").fila_ou_vazia():
        pedido = tarefa.get("pedido") or {}
        abertas.append(dict(nome=tarefa["name"], repo=pedido.get("repo"), frente=pedido.get("frente"), fila=tarefa.get("espera") or "na Fila"))
    return abertas


def decisoes_do_dono():
    abertas = [d for d in crew.decisions().values() if d.get("status") == "open"]
    return crew.module("crew_conversa").open_for_owner(abertas)


def trilha(frente):
    de = {c["numero"] for c in frente.get("continuacoes", [])} or {frente["numero"]}
    return [f for f in frente.get("filhas", []) if f["de"] in de]


def pega_no_mapa(frente, filha):
    return frente["tipo"] == "mapa" and filha["de"] == frente["numero"] and filha["pega"]


def prontas(frente):
    return [f for f in trilha(frente) if f["aberta"] and not f["bloqueada"] and not pega_no_mapa(frente, f)]


def estado(frente):
    filhas = trilha(frente)
    feitas, total = len([f for f in filhas if not f["aberta"]]), len(filhas)
    if frente.get("continuacoes"):
        nomes = " e ".join("«%s» (#%d)" % (c["titulo"], c["numero"]) for c in frente["continuacoes"])
        return "executando %s%s" % (nomes, ": %d de %d feitas" % (feitas, total) if total else "")
    if not frente["aberta"]:
        return "concluída"
    if frente["tipo"] == "mapa":
        return "mapeando: %d de %d tickets resolvidos" % (feitas, total)
    return "andando: %d de %d feitas" % (feitas, total) if total else "aberta, sem sub-issues"


def nome_da_filha(filha):
    return "«%s» (#%d)" % (filha["titulo"], filha["numero"])


def proximo(frente):
    livres = prontas(frente)
    abertas = [f for f in trilha(frente) if f["aberta"]]
    if livres:
        return nome_da_filha(livres[0]) + (" e mais %d pronta(s)" % (len(livres) - 1) if len(livres) > 1 else "")
    pegas = [f for f in abertas if pega_no_mapa(frente, f)]
    if pegas:
        return "%s, já pega" % nome_da_filha(pegas[0])
    if abertas:
        return "nenhuma pronta: %d bloqueada(s)" % len(abertas)
    return "nenhuma sub-issue aberta: fechar a Frente ou abrir a próxima" if frente["aberta"] else "nenhum"


def quem_trabalha(tarefas, decisoes):
    nomes = {t["nome"] for t in tarefas}
    partes = []
    pedidas = [d["id"] for d in decisoes if d.get("worker") in nomes]
    rodando = [t["nome"] for t in tarefas if not t["fila"]]
    na_fila = [t["nome"] for t in tarefas if t["fila"]]
    if pedidas:
        partes.append("o Dono: %s" % ", ".join(pedidas))
    if rodando:
        partes.append("os Workers: %s" % ", ".join(rodando))
    if na_fila:
        partes.append("Folga, na Fila: %s" % ", ".join(na_fila))
    return "; ".join(partes)


def espera(frente, tarefas, decisoes):
    trabalho = quem_trabalha(tarefas, decisoes)
    if trabalho:
        return trabalho
    livres = prontas(frente)
    if livres and set(livres[0]["rotulos"]) & set(frentes().DE_RODADA):
        return "o Chief abrir a rodada com o Dono"
    if livres:
        return "o Chief abrir a próxima Tarefa"
    if any(f["aberta"] for f in trilha(frente)):
        return "os bloqueios"
    return "o Chief" if frente["aberta"] else "ninguém"


def vista(frente, tarefas, decisoes):
    campos = frente.get("campos")
    return dict(repo=frente["repo"], numero=frente["numero"], titulo=frente["titulo"], tipo=frente["tipo"], aberta=frente["aberta"],
                url=frente.get("url", ""), estado=estado(frente), proximo=(campos or {}).get("passo") or proximo(frente), espera=espera(frente, tarefas, decisoes),
                campos=campos, avisos=crew.module("crew_frente_campos").avisos(frente),
                tarefas=tarefas, abertas=[f for f in trilha(frente) if f["aberta"]])


def visao():
    todas, tarefas, decisoes = frentes().todas(), tarefas_abertas(), decisoes_do_dono()
    por_frente, avulsas = {}, []
    for tarefa in tarefas:
        dela = frentes().da_tarefa(todas, tarefa)
        if dela:
            por_frente.setdefault((dela["repo"], dela["numero"]), []).append(tarefa)
        else:
            avulsas.append(tarefa)
    vistas = []
    for frente in todas:
        delas = por_frente.get((frente["repo"], frente["numero"]), [])
        if frente["aberta"] or frente.get("continuacoes") or delas:
            vistas.append(vista(frente, delas, decisoes))
    return vistas, avulsas


def nome_da_tarefa(tarefa):
    sem_frente = " (Frente %s não achada)" % tarefa["frente"] if tarefa.get("frente") else ""
    return tarefa["nome"] + (" na Fila" if tarefa["fila"] else "") + sem_frente


def cabecalho(v):
    return "[%s#%d · %s%s]" % (v["repo"], v["numero"], v["tipo"], "" if v["aberta"] else " fechado" if v["tipo"] == "mapa" else " fechada")


def linhas_das_frentes(vistas, avulsas):
    lidas = frentes().lidas()
    erros, com_aviso = lidas.get("erros", {}), ["%s#%d" % (v["repo"], v["numero"]) for v in vistas if v["avisos"]]
    out = ["## Frentes (%d)" % len(vistas), "lidas do GitHub %s" % crew.ago(lidas.get("at")) if lidas else "- " + FALTA]
    out += ["com aviso: %s" % ", ".join(com_aviso)] if com_aviso else []
    out += ["- sem leitura de %s: %s" % (repo, erro) for repo, erro in sorted(erros.items())]
    for v in vistas:
        out.append("- **%s** %s %s" % (v["titulo"], cabecalho(v), v["estado"]))
        out.append("  - próximo passo: %s · espera: %s" % (v["proximo"], v["espera"]))
        out += ["  - %s" % linha for linha in crew.module("crew_frente_campos").linhas(v)]
        if v["tarefas"]:
            out.append("  - Tarefas: %s" % ", ".join(nome_da_tarefa(t) for t in v["tarefas"]))
    out += ["", "## Avulsas (%d)" % len(avulsas)] + ["- %s" % nome_da_tarefa(t) for t in avulsas]
    return out + [""]


def achar(texto, todas):
    destino = frentes().alvo(texto)
    if not destino:
        raise Fail("frente", "%r não é uma Frente: use o número da issue, como #26 ou home-repo#26" % texto)
    achadas = [f for f in todas if frentes().e_dela(f, destino)]
    if len(achadas) > 1:
        raise Fail("frente", "mais de uma Frente com o número %d: %s; diga o repo, como home-repo#%d" % (
            destino[1], ", ".join("%s#%d" % (f["repo"], f["numero"]) for f in achadas), destino[1]))
    if not achadas:
        raise Fail("frente", "nenhuma Frente %s: as Frentes são os mapas do wayfinder e as issues com o rótulo `frente` (veja `mesa`)" % texto)
    return achadas[0]


def vista_pedida(texto):
    alvo = achar(texto, frentes().todas())
    vistas, _ = visao()
    achada = next((v for v in vistas if (v["repo"], v["numero"]) == (alvo["repo"], alvo["numero"])), None)
    return achada or vista(alvo, [], decisoes_do_dono())


def linhas_do_quadro(v):
    out = ["# Quadro: %s" % v["titulo"], ("%s %s" % (cabecalho(v), v["url"])).strip(), "",
           "- estado: %s" % v["estado"], "- próximo passo: %s" % v["proximo"], "- espera: %s" % v["espera"],
           *["- %s" % linha for linha in crew.module("crew_frente_campos").linhas(v)], "", *crew.module("crew_busca").linhas()]
    out.append("## Abertas (%d)" % len(v["abertas"]))
    out += ["- #%d %s: %s" % (f["numero"], f["titulo"], "bloqueada" if f["bloqueada"] else "pronta") for f in v["abertas"]]
    linhas = {x["nome"]: x["texto"] for x in crew.module("crew_mesa").crew_painel().linhas(crew.workers(), crew.decisions(), crew.STATE)}
    out += ["", "## Tarefas (%d)" % len(v["tarefas"])]
    out += ["- %s" % ("%s na Fila: %s" % (t["nome"], t["fila"]) if t["fila"] else linhas.get(t["nome"], t["nome"]).strip()) for t in v["tarefas"]]
    nomes = {t["nome"] for t in v["tarefas"]}
    pedidas = [d for d in decisoes_do_dono() if d.get("worker") in nomes]
    out += ["", "## Decisões esperando o Dono (%d)" % len(pedidas)]
    out += ["- **%s** [%s] %s. Responder: `python scripts/crew.py answer %s \"...\"`" % (d["id"], d["worker"], crew.first_line(d["question"]), d["id"])
            for d in pedidas]
    return out


def quadro(a):
    v = vista_pedida(a.frente)
    if a.json:
        return dict(ok=True, frente=v)
    return "\n".join(linhas_do_quadro(v))


def mesa(a):
    crew.ensure_watcher(puxar=False)
    if getattr(a, "frente", None):
        return quadro(a)
    return crew.module("crew_mesa_texto").texto(a, visao())


def registrar(sub):
    s = sub.add_parser("mesa", aliases=["board"], help="the whole Time in one view, the Mesa as text for the chief: decisions waiting for the owner, each Frente "
                       "with its state, next step and who it waits for, the avulsas Tarefas, running, ready to review, quota and machines; `board` is its old name")
    s.add_argument("--frente", help="only the Quadro of this Frente, as its issue (e.g. #26 or home-repo#26)")
    s.add_argument("--json", action="store_true", help="machine-readable instead of text")
    s.add_argument("--tudo", action="store_true", help="show every item and the full questions instead of the five-item summary")
    s.add_argument("--arquivo", action="store_true", help="only what the Mesa moved to its one-line archive: asks of workers closed over 3 days ago and old panels closed without a report")
    s.set_defaults(fn=lambda a: crew.cmd_mesa(a))
