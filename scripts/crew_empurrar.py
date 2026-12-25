import hashlib
import json
import os
import subprocess

Fail = None
crew = None

COMANDO_NA_VPS = os.environ.get("CREW_CHIEF_CREW", "python3 ~/home-repo/scripts/crew.py")
LOTE = 500
ESPERA = 60
INTERVALO = 60
ULTIMO_ENVIO = {}


def destino():
    return os.environ.get("CREW_CHIEF_EM")


def arquivo():
    return os.path.join(crew.STATE, "_empurrar.json")


def maquina():
    return crew.module("crew_recursos").aqui()


def estado_de(meta):
    relatorio = crew.file_text(meta["report"]) if meta.get("report") else ""
    visto = crew.file_state(meta["state_file"])
    return dict(meta=meta, state=visto, relatorio=relatorio, causa=crew.module("crew_causa").da_parada(visto))


def ler_log():
    if not os.path.exists(crew.EVENTS):
        return None, []
    with open(crew.EVENTS, "rb") as f:
        bruto = f.read()
    inteiro = bruto[:bruto.rfind(b"\n") + 1]
    eventos = []
    for linha in inteiro.decode("utf-8", "replace").split("\n")[:-1]:
        try:
            eventos.append(json.loads(linha))
        except ValueError:
            continue
    log = hashlib.sha256(inteiro.split(b"\n", 1)[0]).hexdigest()[:16] if inteiro.strip() else None
    return log, [e for e in eventos if isinstance(e, dict) and e.get("kind")]


def pacote(enviado):
    log, eventos = ler_log()
    mesmo_log = not enviado.get("log") or enviado["log"] == log
    cursor = min(enviado.get("cursor", 0) if mesmo_log else 0, len(eventos))
    abertos = crew.workers()
    workers = {m["name"]: dict(caminho=m["caminho"], ilegivel=m["ilegivel"]) for m in crew.ilegiveis()}
    workers.update((m["name"], estado_de(m)) for m in abertos)
    return dict(maquina=maquina(), log=log, desde=cursor, total=len(eventos), eventos=eventos[cursor:cursor + LOTE],
                abertos=[m["name"] for m in abertos], fila=[t["name"] for t in crew.module("crew_registro").fila_ou_vazia()], workers=workers,
                pedidos=[d for d in crew.decisions().values() if d.get("status") == "open"])


def enviar(conteudo):
    comando = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", destino(), "%s receber %s" % (COMANDO_NA_VPS, conteudo["maquina"])]
    feito = subprocess.run(comando, input=json.dumps(conteudo, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8", timeout=ESPERA)
    if not feito.stdout.strip():
        raise ValueError("ssh %s saiu com %d: %s" % (destino(), feito.returncode, feito.stderr.strip()[-300:]))
    return json.loads(feito.stdout)


def rodada():
    if not destino() or maquina() not in crew.module("crew_maquinas").MAQUINAS:
        return None
    agora = crew.time.time()
    if agora - ULTIMO_ENVIO.get("t", agora - INTERVALO) < INTERVALO:
        return None
    ULTIMO_ENVIO["t"] = agora
    conteudo = pacote(crew.file_state(arquivo()))
    try:
        resposta = enviar(conteudo)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return "não chegou à VPS (o que ficou vai na próxima rodada): %s" % e
    if not resposta.get("ok") or not isinstance(resposta.get("cursor"), int):
        return "a VPS recusou: %s" % resposta.get("error", resposta)
    crew.write_text(arquivo(), json.dumps(dict(cursor=resposta["cursor"], log=conteudo["log"], em=crew.now())))
    return None
