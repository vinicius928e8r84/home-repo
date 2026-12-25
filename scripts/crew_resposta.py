Fail = None
crew = None


def fechar(id_na_vps, resposta, no_lugar_de=None):
    with crew.module("crew_fila").trancar(crew.DECISIONS, "answer", "a lista de perguntas está trancada"):
        entrada = crew.decisions().get(id_na_vps, {})
        em_curso = entrada.get("entrega") == "indo" and entrada.get("answer") == no_lugar_de
        if entrada.get("status") != "open" and not em_curso:
            return
        decisoes = crew.module("crew_decisoes")
        decisoes.gravar(dict(decisoes.LIMPA, id=id_na_vps, status="answered", entrega="feita", answered_at=decisoes.agora().isoformat(), answer=resposta))
    crew.emit("decision_answered", entrada["worker"], id=id_na_vps, answer=resposta)


def fechar_respondidas(maquina, eventos, pedidos):
    mapa = crew.module("crew_frota").pedidos_de(maquina)
    abertas = {p.get("id") for p in pedidos or [] if isinstance(p, dict)}
    for evento in eventos:
        local = evento.get("id")
        if evento["kind"] == "decision_answered" and local in mapa and local not in abertas:
            fechar(mapa[local], evento.get("answer"))


def levar(maquina, id_na_vps, local, texto):
    try:
        return crew.module("crew_frota").repassar(maquina, ["answer", "--", local, texto])
    except Fail as erro:
        _, ja_respondida, recebida = erro.error.partition("%s was already answered: " % local)
        if not ja_respondida:
            raise
        recebida = recebida.removesuffix(" (delivery did not finish: repeat the same answer)")
        if recebida != texto:
            fechar(id_na_vps, recebida, texto)
            raise
        return dict(ok=True, maquina=maquina, note="o %s já tinha recebido esta resposta" % maquina)
