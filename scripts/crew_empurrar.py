import hashlib
import json
import os
import subprocess
import tempfile

Fail = None
crew = None

COMANDO_NA_VPS = os.environ.get("CREW_CHIEF_CREW", "python3 ~/home-repo/scripts/crew.py")
LOTE = 500
ESPERA = 40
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


def programas(host):
    primeiro = crew.module("crew_remote").ssh_argv(host)
    if os.environ.get("CREW_SSH") or primeiro[0] == "ssh":
        return [primeiro]
    return [primeiro, ["ssh"] + primeiro[1:]]


def tentar(comando, dados):
    with tempfile.TemporaryFile() as entrada:
        entrada.write(dados)
        entrada.seek(0)
        feito = subprocess.run(comando, stdin=entrada, capture_output=True, timeout=ESPERA)
    saida = feito.stdout.decode("utf-8", "replace")
    if not saida.strip():
        raise ValueError("saiu com %d: %s" % (feito.returncode, feito.stderr.decode("utf-8", "replace").strip()[-300:]))
    return json.loads(saida)


def enviar(conteudo):
    remoto = "%s receber %s" % (COMANDO_NA_VPS, conteudo["maquina"])
    dados = json.dumps(conteudo, ensure_ascii=False).encode("utf-8")
    falhas = []
    for programa in programas(destino()):
        try:
            return tentar(programa + [remoto], dados)
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            motivo = "sem resposta em %d s" % ESPERA if isinstance(e, subprocess.TimeoutExpired) else str(e)
            falhas.append("%s: %s" % (programa[0], motivo))
    raise ValueError("nenhum ssh entregou o pacote a %s | %s" % (destino(), " | ".join(falhas)))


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
