import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
import uuid

Fail = None
crew = None

PASSO = "avise"
LIMITE_MINUTOS = 90
ABRIR_SEGUNDOS = 120
LOG_DIAS = 7
FINAL_LINHAS = 6
FINAL_LETRAS = 600
AJUDA = ("run a command in the background and tell the chief when it ends, with exit code, last lines and log; returns at once. "
         "For anything the chief would wait for: CI, a merge, a suite, a render (`avise -- crew.py pesado -- ...`)")


def pasta():
    return os.path.join(crew.STATE, "_avise")


def caminho(ident, sufixo):
    return os.path.join(pasta(), "%s.%s" % (ident, sufixo))


def fichas():
    nomes = sorted(os.listdir(pasta())) if os.path.isdir(pasta()) else []
    return [ficha for ficha in (crew.file_state(os.path.join(pasta(), nome)) for nome in nomes if nome.endswith(".json")) if ficha]


def final_do_log(ident):
    try:
        with open(caminho(ident, "log"), encoding="utf-8", errors="replace") as f:
            linhas = [linha.strip() for linha in f if linha.strip()]
    except OSError:
        return ""
    return " / ".join(linhas[-FINAL_LINHAS:])[-FINAL_LETRAS:]


def contar(ficha, desfecho):
    pane = crew.module("crew_conversa").chief_pane()
    final = final_do_log(ficha["id"])
    crew.tell_chief(pane, "[time] acabou: %s — %s. %sLog: %s" % (
        ficha["nome"], desfecho, "Final: %s. " % final if final else "", caminho(ficha["id"], "log")))
    with contextlib.suppress(FileNotFoundError):
        os.remove(caminho(ficha["id"], "json"))


def matar(filho):
    try:
        os.killpg(filho.pid, signal.SIGTERM)
        filho.wait(10)
    except subprocess.TimeoutExpired:
        os.killpg(filho.pid, signal.SIGKILL)
        filho.wait()
    except ProcessLookupError:
        filho.wait()


def executar(ident):
    ficha = crew.file_state(caminho(ident, "json"))
    ficha["pid"] = os.getpid()
    crew.write_text(caminho(ident, "json"), json.dumps(ficha, ensure_ascii=False))
    comeco = crew.time.time()
    with open(caminho(ident, "log"), "w", encoding="utf-8") as log:
        try:
            filho = subprocess.Popen(ficha["comando"], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        except OSError as e:
            contar(ficha, "não abriu (%s)" % e)
            return
        try:
            rc = filho.wait(ficha["limite"] * 60)
            desfecho = "deu certo" if rc == 0 else "FALHOU (código %d)" % rc
        except subprocess.TimeoutExpired:
            matar(filho)
            desfecho = "CORTADO no limite de %g min" % ficha["limite"]
    contar(ficha, "%s em %d s" % (desfecho, round(crew.time.time() - comeco)))


def comando(a):
    if a.executar:
        executar(a.executar)
        return None
    if os.environ.get("CREW_AGENT_NAME"):
        raise Fail(PASSO, "o aviso vai para o chief; worker espera no próprio terminal")
    cmd = a.comando[1:] if a.comando[:1] == ["--"] else a.comando
    if not cmd:
        raise Fail(PASSO, "dê o comando depois de `--`: crew.py avise --nome \"o que é\" -- <comando>")
    if a.limite <= 0:
        raise Fail(PASSO, "--limite precisa ser maior que zero")
    ident = uuid.uuid4().hex[:8]
    os.makedirs(pasta(), exist_ok=True)
    ficha = dict(id=ident, nome=a.nome or " ".join(cmd)[:80], comando=cmd, limite=a.limite, em=crew.now(), pid=None)
    crew.write_text(caminho(ident, "json"), json.dumps(ficha, ensure_ascii=False))
    filho = subprocess.Popen([sys.executable, os.path.join(crew.ROOT, "scripts", "crew.py"), PASSO, "--executar", ident],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return dict(ok=True, id=ident, pid=filho.pid, log=caminho(ident, "log"), next="siga com o dono; o aviso chega sozinho quando acabar")


def perdida(ficha, agora):
    idade = agora - os.path.getmtime(caminho(ficha["id"], "json"))
    if not ficha.get("pid"):
        return idade > ABRIR_SEGUNDOS
    return idade > ficha["limite"] * 60 + ABRIR_SEGUNDOS or not crew.module("crew_causa").vivo(ficha["pid"])


def rodada():
    agora = crew.time.time()
    for ficha in fichas():
        with contextlib.suppress(FileNotFoundError):
            if perdida(ficha, agora):
                contar(ficha, "MORREU sem terminar")
    for nome in os.listdir(pasta()) if os.path.isdir(pasta()) else []:
        log = os.path.join(pasta(), nome)
        if nome.endswith(".log") and agora - os.path.getmtime(log) > LOG_DIAS * 86400:
            os.remove(log)


def registrar(sub):
    s = sub.add_parser(PASSO, help=AJUDA)
    s.add_argument("--nome", help="what it is, for the notice (default: the command)")
    s.add_argument("--limite", type=float, default=LIMITE_MINUTOS, help="minutes before it is killed and reported as cut (default %d)" % LIMITE_MINUTOS)
    s.add_argument("--executar", help=argparse.SUPPRESS)
    s.add_argument("comando", nargs=argparse.REMAINDER, help="after `--`: the command")
    s.set_defaults(fn=comando)
