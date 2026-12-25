import argparse
import json
import os
import subprocess
import sys
import time
import uuid

try:
    from scripts import crew_pesado_folga as folga
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import crew_pesado_folga as folga

Fail = None
crew = None

PASSO = "pesado"
MAXIMO = 2
MEMORIA_GIB = 5
SONDA_SEGUNDOS = 5
AJUDA = ("run a heavy command (render, montar, conferir, Whisper) when the machine has room: waits by itself for MemAvailable and a free slot, "
         "runs it under systemd-run with a memory cap, and logs wait and duration; `--prioridade dono` goes first (a queue ticket is a file in state/crew/_pesado)")


def pasta():
    return os.path.join(crew.STATE, "_pesado")


def memoria_livre_gib():
    with open("/proc/meminfo") as f:
        for linha in f:
            if linha.startswith("MemAvailable:"):
                return int(linha.split()[1]) / 1048576
    return 0


def vivo(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def fichas():
    saida = []
    for nome in sorted(os.listdir(pasta())) if os.path.isdir(pasta()) else []:
        if not nome.endswith(".json"):
            continue
        caminho = os.path.join(pasta(), nome)
        try:
            with open(caminho, encoding="utf-8") as f:
                ficha = json.load(f)
        except (OSError, ValueError):
            continue
        if vivo(ficha.get("filho") or ficha["pid"]):
            saida.append(ficha)
        else:
            os.remove(caminho)
    return saida


def ordem(ficha):
    return (ficha["prioridade"] != "dono", ficha["em"], ficha["id"])


def gravar(ficha):
    caminho = os.path.join(pasta(), ficha["id"] + ".json")
    with open(caminho + ".novo", "w", encoding="utf-8") as f:
        json.dump(ficha, f)
    os.replace(caminho + ".novo", caminho)


def minha_vez(ficha, maximo, minimo_gib, medidor=None):
    sobra = medidor is not None and medidor.cabe()
    with crew.module("crew_fila").trancar(os.path.join(pasta(), "vez.json"), PASSO, "a vez das rodadas pesadas"):
        todas = fichas()
        rodando = [x for x in todas if x["estado"] == "roda"]
        esperando = sorted((x for x in todas if x["estado"] == "espera"), key=ordem)
        na_frente = bool(esperando) and esperando[0]["id"] != ficha["id"]
        extras = [x for x in rodando if x.get("extra")] if medidor else []
        cheia = len(rodando) - len(extras) >= maximo
        if na_frente or (cheia and not (sobra and len(extras) < folga.VAGAS)) or memoria_livre_gib() < minimo_gib:
            return False
        ficha["estado"] = "roda"
        if cheia:
            ficha["extra"] = True
        gravar(ficha)
        return True


def envolver(comando, dono):
    cpu = ["-p", "CPUWeight=1000"] if dono else []
    return ["nice", "-n", "5" if dono else "19", "systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=3G"] + cpu + ["--"] + comando


def registrar_rodada(ficha, espera, duracao, rc):
    linha = dict(at=crew.now(), worker=ficha["worker"], prioridade=ficha["prioridade"], comando=ficha["comando"], espera_s=espera, duracao_s=duracao, rc=rc, **({"extra": True} if ficha.get("extra") else {}))
    os.makedirs(os.path.join(crew.STATE, "_log"), exist_ok=True)
    with open(os.path.join(crew.STATE, "_log", "pesado.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    crew.emit("pesado", ficha["worker"], prioridade=ficha["prioridade"], espera_s=espera, duracao_s=duracao, rc=rc)


def rodar(comando, prioridade, maximo, minimo_gib):
    return rodar_na_vez(comando, prioridade, lambda ficha: minha_vez(ficha, maximo, minimo_gib))


def rodar_na_vez(comando, prioridade, chegou):
    dono = prioridade == "dono"
    ficha = dict(id=uuid.uuid4().hex, pid=os.getpid(), em=time.time(), estado="espera", prioridade=prioridade, comando=os.path.basename(comando[0]), worker=os.environ.get("CREW_AGENT_NAME") or "chief")
    os.makedirs(pasta(), exist_ok=True)
    gravar(ficha)
    try:
        while not chegou(ficha):
            time.sleep(SONDA_SEGUNDOS)
        comeco = time.time()
        espera = round(comeco - ficha["em"])
        ambiente = {**os.environ, "CREW_PESADO_ID": ficha["id"], "CREW_PESADO_ESPERA_S": str(espera)}
        if ficha.get("extra"):
            comando, ambiente[folga.MARCA] = folga.nos_extras(comando), "1"
        filho = subprocess.Popen(envolver(comando, dono), env=ambiente)
        ficha["filho"] = filho.pid
        gravar(ficha)
        rc = filho.wait()
        rc = 128 - rc if rc < 0 else rc
        registrar_rodada(ficha, espera, round(time.time() - comeco), rc)
        return rc
    finally:
        try:
            os.remove(os.path.join(pasta(), ficha["id"] + ".json"))
        except OSError:
            pass


def comando(a):
    cmd = a.comando[1:] if a.comando[:1] == ["--"] else a.comando
    if not cmd:
        raise Fail(PASSO, "dê o comando depois de `--`: crew.py pesado -- <comando>")
    maximo = a.max or int(os.environ.get("CREW_PESADO_MAX") or MAXIMO)
    minimo = float(os.environ.get("CREW_PESADO_MEM_GIB") or MEMORIA_GIB)
    medidor = None if a.max else folga.Medidor()
    sys.exit(rodar_na_vez(cmd, a.prioridade or "normal", lambda ficha: minha_vez(ficha, maximo, minimo, medidor)))


def registrar(sub):
    s = sub.add_parser(PASSO, help=AJUDA)
    s.add_argument("--prioridade", choices=("dono",), help="something the owner is waiting for: goes first in line, with more CPU")
    s.add_argument("--max", type=int, help="heavy runs at the same time (default 2, or CREW_PESADO_MAX)")
    s.add_argument("comando", nargs=argparse.REMAINDER, help="after `--`: the command")
    s.set_defaults(fn=comando)
