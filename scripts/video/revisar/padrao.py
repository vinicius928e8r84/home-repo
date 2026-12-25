import os
import re
import shlex
from pathlib import Path

VERSAO = re.compile(r"^(?P<parte>.+)-v(?P<n>\d+)$")
USO = "python -m scripts.video revisar"


def pasta_dos_dados():
    return Path(os.environ.get("VIDEO_DADOS", os.path.expanduser("~/video-dados")))


def pasta_das_notas():
    return pasta_dos_dados() / "retro-respostas"


def versao_de(video):
    achou = VERSAO.match(Path(video).stem)
    return (achou["parte"], int(achou["n"])) if achou else (Path(video).stem, None)


def anterior(video):
    parte, n = versao_de(video)
    if n is None:
        return None
    irmas = []
    for irma in Path(video).parent.glob(f"{parte}-v*.mp4"):
        da_irma, numero = versao_de(irma)
        if da_irma == parte and numero is not None and numero < n:
            irmas.append((numero, irma))
    return max(irmas)[1] if irmas else None


def notas_da_versao(parte, n):
    achadas = sorted(pasta_das_notas().glob(f"feedback-dono-{parte}-v{n}-*.md"), key=lambda p: (p.stat().st_mtime, p.name))
    return achadas[-1] if achadas else None


def notas_anteriores(video):
    antes = anterior(video)
    if antes is None:
        return None
    return notas_da_versao(*versao_de(antes))


def comando(video):
    partes = [USO, shlex.quote(str(video))]
    antes = anterior(video)
    if antes is not None:
        partes += ["--antes", shlex.quote(str(antes))]
    notas = notas_anteriores(video)
    if notas is not None:
        partes += ["--notas", shlex.quote(str(notas))]
    return " ".join(partes)


def aviso(video):
    linhas = ["versão nova: ela só vai ao dono pela página revisar (docs/video/revisar.md). Rode:", f"  {comando(video)}"]
    if anterior(video) is not None and notas_anteriores(video) is None:
        linhas.append("  (não achei as notas do dono na versão anterior em retro-respostas/; sem --notas a página abre vazia)")
    return "\n".join(linhas)
