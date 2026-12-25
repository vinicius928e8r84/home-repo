import signal
import subprocess
import sys
from pathlib import Path

from scripts.video.conferir.medicao import SAIDA_ESTOUROU
from scripts.video.montar.base import dizer

TETO_S = 600
REPO = Path(__file__).resolve().parents[3]


def pasta_de(P):
    return P.trab.parent / P.saida.stem


def comando(P):
    pasta = pasta_de(P)
    return [sys.executable, "-m", "scripts.video", "conferir", str(P.saida), "--parte", str(P.arq), "--raiz", str(P.raiz),
            "--saida", str(pasta / "conferir.json"), "--relatorio", str(pasta / "conferir.md")]


def esperar(processo, teto):
    try:
        return processo.wait(teto)
    except subprocess.TimeoutExpired:
        processo.send_signal(signal.SIGTERM)
        try:
            processo.wait(20)
        except subprocess.TimeoutExpired:
            processo.kill()
            processo.wait()
        return None


def duracao_s(video):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], capture_output=True, text=True, timeout=60, check=False)
        return float(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0.0


def teto_do(P):
    return max(TETO_S, duracao_s(P.saida))


def rodar(P, teto=None):
    teto = teto or teto_do(P)
    pasta = pasta_de(P)
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        for nome in ("conferir.json", "conferir.md"):
            (pasta / nome).unlink(missing_ok=True)
        with (pasta / "conferir.log").open("wb") as log:
            saiu = esperar(subprocess.Popen(comando(P), cwd=REPO, stdout=log, stderr=log), teto)
    except OSError as erro:
        dizer(f"aviso: rascunho não conferido: {erro}")
        return
    if saiu in (0, 1, SAIDA_ESTOUROU) and (pasta / "conferir.md").is_file():
        dizer((pasta / "conferir.md").read_text(encoding="utf-8"))
        return
    motivo = f"passou de {teto:g} s" if saiu is None else f"o conferir saiu com {saiu}"
    dizer(f"aviso: rascunho não conferido: {motivo}; veja {pasta / 'conferir.log'}")
