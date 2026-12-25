Fail = None
crew = None


def fechar(id_na_vps, resposta):
    with crew.module("crew_fila").trancar(crew.DECISIONS, "answer", "a lista de perguntas está trancada"):
        entrada = crew.decisions().get(id_na_vps, {})
        if entrada.get("status") != "open":
            return
        crew.log_decision(dict(id=id_na_vps, status="answered", answered_at=crew.now(), answer=resposta))
    crew.emit("decision_answered", entrada["worker"], id=id_na_vps, answer=resposta)


def fechar_respondidas(maquina, eventos, pedidos):
    mapa = crew.module("crew_frota").pedidos_de(maquina)
    abertas = {p.get("id") for p in pedidos or [] if isinstance(p, dict)}
    for evento in eventos:
        local = evento.get("id")
        if evento["kind"] == "decision_answered" and local in mapa and local not in abertas:
            fechar(mapa[local], evento.get("answer"))


def entregar(maquina, id_na_vps, local, texto):
    try:
        resposta = crew.module("crew_frota").repassar(maquina, ["answer", "--", local, texto])
    except Fail as erro:
        _, ja_respondida, recebida = erro.error.partition("%s was already answered: " % local)
        if not ja_respondida:
            raise
        fechar(id_na_vps, recebida)
        if recebida != texto:
            raise
        resposta = dict(ok=True, maquina=maquina, note="o %s já tinha recebido esta resposta" % maquina)
    fechar(id_na_vps, texto)
    return dict(resposta, id=id_na_vps, na_maquina=local)
