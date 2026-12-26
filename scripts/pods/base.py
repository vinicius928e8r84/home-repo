import contextlib
import datetime
import fcntl
import json
import logging
import os
import re
import subprocess
import sys
import time

LOG = logging.getLogger("pods")
AQUI = os.path.dirname(os.path.realpath(__file__))
PASTA = os.path.expanduser(os.environ.get("PODS_DIR", "~/.local/share/pods"))
CREW = os.environ.get("PODS_CREW", os.path.expanduser("~/home-repo/scripts/crew.py"))
TETO, RECUSA = 10.0, 9.0
SEGURANCA_SEGUNDOS, REPETE_AVISO_SEGUNDOS = 600, 900
DISCO_GB, DISCO_HORA = 40, 0.10 / 730
REPOS = ("home-repo", "PerpetualMiner")
SEGREDO = os.path.expanduser(os.environ.get("PODS_SEGREDO", "~/.config/pods/claude-token"))
FORMA_DO_SEGREDO = re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")


def caminho(nome):
    return os.path.join(PASTA, nome)


def ler():
    try:
        with open(caminho("estado.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return dict(gasto_anterior=0.0, pods={}, tarefas=[])


@contextlib.contextmanager
def trancado(nome, espera=True):
    os.makedirs(PASTA, mode=0o700, exist_ok=True)
    with open(caminho(nome), "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | (0 if espera else fcntl.LOCK_NB))
        yield


@contextlib.contextmanager
def mudar():
    with trancado("estado.lock"):
        estado = ler()
        yield estado
        with open(caminho("estado.novo"), "w", encoding="utf-8") as f:
            json.dump(estado, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(caminho("estado.novo"), caminho("estado.json"))


def anotar(texto):
    linha = "%s %s" % (datetime.datetime.now().strftime("%d/%m %H:%M:%S"), texto)
    LOG.info(linha)
    with open(caminho("pods.log"), "a", encoding="utf-8") as f:
        f.write(linha + "\n")


def avisar(texto):
    anotar(texto)
    try:
        subprocess.run([sys.executable, CREW, "tell", "chief", "pods: " + texto], capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError) as e:
        anotar("o aviso não chegou ao chief: %s" % type(e).__name__)


def avisar_sem_repetir(texto):
    agora = time.time()
    with mudar() as estado:
        recentes = {aviso: quando for aviso, quando in estado.get("avisados", {}).items() if agora - quando < REPETE_AVISO_SEGUNDOS}
        repetido = texto in recentes
        estado["avisados"] = dict({texto: agora}, **recentes)
    (anotar if repetido else avisar)(texto)


def vivos(estado):
    return {nome: pod for nome, pod in estado["pods"].items() if not pod.get("apagado")}


def gasto(estado, agora):
    return estado["gasto_anterior"] + sum((max(0, (p.get("apagado") or agora) - p["criado"]) / 3600) * (p["preco"] + DISCO_GB * DISCO_HORA)
                                          for p in estado["pods"].values())


def ssh_argv(nome, *opcoes):
    return ["ssh", "-F", caminho("ssh.config"), *opcoes, nome]


def no_pod(nome, comando, prazo=60, entrada=None):
    return subprocess.run(ssh_argv(nome, "-o", "BatchMode=yes") + [comando], input=entrada, capture_output=True, text=True, errors="replace",
                          timeout=prazo, check=False)


def deu_certo(nome, comando, prazo=60):
    try:
        return no_pod(nome, comando, prazo).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def segredo():
    try:
        with open(SEGREDO, encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        raise SystemExit("falta o login do Claude: rode `pods entrar` uma vez") from None
