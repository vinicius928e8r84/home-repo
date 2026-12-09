import json
import os
import subprocess

Fail = None
crew = None

COMANDO_NA_VPS = os.environ.get("CREW_CHIEF_CREW", "python3 ~/home-repo/scripts/crew.py")
LOTE = 500
ESPERA = 60
ILEGIVEL = dict(kind="linha_ilegivel")


def destino():
    return os.environ.get("CREW_CHIEF_EM")


def arquivo():
    return os.path.join(crew.STATE, "_empurrar.json")


def maquina():
    return crew.module("crew_recursos").aqui()


def estado_de(meta):
    relatorio = crew.file_text(meta["report"]) if meta.get("report") else ""
    return dict(meta=meta, state=crew.file_state(meta["state_file"]), relatorio=relatorio)


def pacote(cursor):
    eventos = [e if isinstance(e, dict) and e.get("kind") else ILEGIVEL for e in crew.read_events()]
    cursor = min(cursor, len(eventos))
    abertos = crew.workers()
    return dict(maquina=maquina(), desde=cursor, total=len(eventos), eventos=eventos[cursor:cursor + LOTE],
                abertos=[m["name"] for m in abertos], workers={m["name"]: estado_de(m) for m in abertos})


def enviar(conteudo):
    comando = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", destino(), "%s receber %s" % (COMANDO_NA_VPS, conteudo["maquina"])]
    feito = subprocess.run(comando, input=json.dumps(conteudo, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8", timeout=ESPERA)
    linhas = feito.stdout.strip().splitlines()
    if not linhas:
        raise ValueError("ssh %s saiu com %d: %s" % (destino(), feito.returncode, feito.stderr.strip()[-300:]))
    return json.loads(linhas[-1])


def rodada():
    if not destino() or maquina() not in crew.module("crew_maquinas").MAQUINAS:
        return None
    conteudo = pacote(crew.file_state(arquivo()).get("cursor", 0))
    try:
        resposta = enviar(conteudo)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return "não chegou à VPS (o que ficou vai na próxima rodada): %s" % e
    if not resposta.get("ok") or not isinstance(resposta.get("cursor"), int):
        return "a VPS recusou: %s" % resposta.get("error", resposta)
    crew.write_text(arquivo(), json.dumps(dict(cursor=resposta["cursor"], em=crew.now())))
    return None
