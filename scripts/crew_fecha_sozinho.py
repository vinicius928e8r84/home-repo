import contextlib
import io
import os
import re
import types

Fail = None
crew = None

PEDIDOS_DO_DONO = "~/video-dados/links-do-dono/pedidos.jsonl"
ENCERRADO = ("feito", "recado")
CHEGOU = ("told", "decision_answered")
FRACAO_QUE_O_EVENTO_NAO_GRAVA = 1 / 60


def recado_sem_turno(meta):
    parou = crew.file_state(meta["state_file"]).get("at")
    chegaram = [e["at"] for e in crew.read_events() if e and e["kind"] in CHEGOU and e["worker"] == meta["name"]]
    return bool(chegaram) and (not parou or crew.minutes_since(chegaram[-1]) <= crew.minutes_since(parou) + FRACAO_QUE_O_EVENTO_NAO_GRAVA)


def pedidos_do_dono(nome):
    caminho, ultimo = os.path.expanduser(PEDIDOS_DO_DONO), {}
    for linha in crew.jsonl_entries(caminho, crew.jsonl_lines(caminho))[0]:
        if linha.get("tipo") == "estado":
            ultimo[linha["id"]] = linha
    return [ident for ident, linha in ultimo.items() if linha["estado"] not in ENCERRADO and nome in re.split(r"[,\s]+", linha.get("quem") or "")]


def recusar(meta):
    motivos = ["recebeu recado depois do último turno"] if recado_sem_turno(meta) else []
    pedidos = pedidos_do_dono(meta["name"])
    if pedidos:
        motivos.append("está com pedido do dono em andamento (%s)" % ", ".join(pedidos[:3]))
    if motivos:
        raise Fail("close", "%s não fecha sozinho: %s" % (meta["name"], " e ".join(motivos)))


def livre(meta):
    try:
        recusar(meta)
    except Fail:
        return False
    return not crew.module("crew_destino").em_servico(meta)


def fechar(meta, porque):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            crew.cmd_close(types.SimpleNamespace(name=meta["name"], force=False, sozinho=porque))
    except Fail as e:
        crew.module("crew_vigia").avisar_erro("close", e.error)
        return False
    return True


def o_primeiro_que_der(metas, porque):
    candidatos = [meta for meta in metas if livre(meta)]
    if not candidatos:
        return False
    paginas = paginas_do_dono()
    return any(fechar(meta, porque) for meta in candidatos if not crew.module("crew_dono").tem_pagina(meta["worktree"], paginas))


def paginas_do_dono():
    abertas = [d for d in crew.decisions().values() if d.get("status") == "open"]
    return crew.module("crew_dono").paginas_esperando(" ".join("%s %s" % (d["question"], d.get("recommend") or "") for d in abertas))


def autoria(a):
    porque = getattr(a, "sozinho", None)
    if porque:
        return dict(quem="vigia", motivo=porque)
    return dict(quem=os.environ.get("CREW_AGENT_NAME") or "chief", motivo="close com --force" if a.force else "close")
