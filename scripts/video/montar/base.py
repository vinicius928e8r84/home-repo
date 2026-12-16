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
