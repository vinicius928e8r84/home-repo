import ctypes
import fcntl
import re
import subprocess
import sys
from pathlib import Path

FF = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin"]


class ErroDeMontagem(Exception):
    pass


def par(x):
    return int(round(x / 2)) * 2


def mmss(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower())


def rodar(cmd, **kw):
    return subprocess.run(cmd, check=False, **kw)


CANO = 1 << 20
M_TRIM_THRESHOLD, M_MMAP_THRESHOLD = -1, -3


def com_cano_largo(proc):
    for ponta in (proc.stdin, proc.stdout):
        if ponta is not None:
            try:
                fcntl.fcntl(ponta, fcntl.F_SETPIPE_SZ, CANO)
            except (OSError, AttributeError, TypeError, ValueError):
                continue
    return proc


def segurar_memoria():
    try:
        libc = ctypes.CDLL(None)
        return bool(libc.mallopt(M_MMAP_THRESHOLD, 32 << 20) and libc.mallopt(M_TRIM_THRESHOLD, 256 << 20))
    except (OSError, AttributeError):
        return False


def dizer(texto, flush=False):
    sys.stdout.write(texto + "\n")
    if flush:
        sys.stdout.flush()


def caminho_de(raiz, p):
    p = Path(p)
    return p if p.is_absolute() else Path(raiz) / p


def sem_perda(pd):
    c = pd.codificacao
    return list(c.sem_perda) + list(c.cor) + ["-threads", str(c.fios)]


def final_video(pd):
    c = pd.codificacao
    return list(c.final_video) + list(c.cor) + ["-threads", str(c.fios_final)]
