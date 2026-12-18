import shutil
import subprocess
import sys

from scripts.video.montar.base import dizer


def comando(P):
    base = [sys.executable, "-m", "scripts.video", "conferir", "--aquecer", "--parte", str(P.arq), "--raiz", str(P.raiz), "--threads", "2"]
    if shutil.which("systemd-run"):
        return ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=4G", "nice", "-n", "19"] + base
    return ["nice", "-n", "19"] + base


def iniciar(P):
    try:
        return subprocess.Popen(comando(P), cwd=str(P.raiz), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as erro:
        dizer(f"aquecimento do conferir não começou: {erro}")
        return None


def esperar(processo):
    if processo is None:
        return
    saida, _ = processo.communicate()
    dizer(f"aquecimento do conferir: {'pronto' if not processo.returncode else 'falhou (o conferir mede sozinho)'}")
    if processo.returncode:
        dizer(saida.decode("utf-8", "replace").strip()[-400:])


def parar(processo):
    if processo is not None and processo.poll() is None:
        processo.terminate()
        processo.wait()
