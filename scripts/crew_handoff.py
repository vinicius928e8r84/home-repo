import json
import os

Fail = None
crew = None

COMPACTACOES = 2


def arquivo(nome):
    return os.path.join(crew.STATE, nome, "handoff.json")


def compactacoes_de(meta):
    pi_dir = crew.module("crew_retomada").pi_dir(meta)
    sessao = crew.module("crew_sessao")
    caminhos = sessao.sessoes_do_worker(pi_dir, meta["worktree"], meta.get("started"))
    return len(sessao.somar(caminhos)["compactacoes"])


def rodada():
    for meta in crew.workers():
        if meta.get("host") or crew.file_state(arquivo(meta["name"])).get("avisado"):
            continue
        feitas = compactacoes_de(meta)
        if feitas >= COMPACTACOES:
            crew.emit("handoff", meta["name"], compactacoes=feitas)
            crew.write_text(arquivo(meta["name"]), json.dumps(dict(avisado=True, compactacoes=feitas)))
