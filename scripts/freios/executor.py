import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from scripts.freios.ambiente import PASTA

RAIZ_DAS_FERRAMENTAS = PASTA.parents[1]
MEMORIA_MAXIMA = "2G"
LINHAS_DA_SAIDA = 40
ESPERA_DEPOIS_DE_MATAR = 5
PADRAO_DA_MEMORIA = re.compile(r'^MEMORIA_MAXIMA = "(\d+[MG])"$', re.MULTILINE)
_SYSTEMD = {}


@dataclass
class Resultado:
    modulo: str
    passou: bool
    saida: str
    duracao: float
    motivo: str = ""
    gravacao: str = ""


def ambiente_do_filho():
    ambiente = {nome: valor for nome, valor in os.environ.items() if not nome.startswith("GIT_")}
    antigo = ambiente.get("PYTHONPATH")
    ambiente["PYTHONPATH"] = str(RAIZ_DAS_FERRAMENTAS) + (os.pathsep + antigo if antigo else "")
    return ambiente


def systemd_disponivel():
    if "ok" not in _SYSTEMD:
        executavel = shutil.which("systemd-run")
        sonda = [executavel, "--user", "--scope", "-q", "-p", f"MemoryMax={MEMORIA_MAXIMA}", "true"] if executavel else None
        try:
            _SYSTEMD["ok"] = bool(sonda) and subprocess.run(sonda, capture_output=True, check=False, timeout=15).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            _SYSTEMD["ok"] = False
    return _SYSTEMD["ok"]


def memoria_do_modulo(raiz, caminho):
    try:
        achado = PADRAO_DA_MEMORIA.search(Path(raiz, caminho).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        achado = None
    return achado.group(1) if achado else MEMORIA_MAXIMA


def prefixo_de_contencao(memoria=MEMORIA_MAXIMA):
    nice = ["nice", "-n", "19"] if shutil.which("nice") else []
    if systemd_disponivel():
        return ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={memoria}", *nice]
    return nice


def nome_do_modulo(caminho):
    return caminho[:-3].replace("/", ".")


def _matar(processo):
    try:
        os.killpg(processo.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        processo.kill()


def _recolher(processo):
    try:
        return processo.communicate(timeout=ESPERA_DEPOIS_DE_MATAR)[0]
    except subprocess.TimeoutExpired as erro:
        bruto = erro.output
    for cano in (processo.stdout, processo.stderr, processo.stdin):
        if cano:
            cano.close()
    try:
        processo.wait(timeout=ESPERA_DEPOIS_DE_MATAR)
    except subprocess.TimeoutExpired:
        pass
    return bruto


def _cauda(texto):
    return "\n".join(texto.strip().splitlines()[-LINHAS_DA_SAIDA:])


def rodar_modulo(raiz, caminho, limite):
    pasta = tempfile.mkdtemp(prefix="freios-")
    gravacao = str(Path(pasta) / "gravacao.json")
    memoria = memoria_do_modulo(raiz, caminho)
    comando = [*prefixo_de_contencao(memoria), sys.executable, "-m", "scripts.freios.gravador", nome_do_modulo(caminho), gravacao, "unittest"]
    inicio = time.monotonic()
    processo = subprocess.Popen(
        comando, cwd=raiz, env=ambiente_do_filho(), stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
    )
    try:
        bruto, _ = processo.communicate(timeout=limite)
        motivo = ""
    except subprocess.TimeoutExpired:
        _matar(processo)
        bruto = _recolher(processo)
        motivo = f"passou do limite de {limite:g} s e foi morto"
    saida = _cauda((bruto or b"").decode("utf-8", errors="replace"))
    if not motivo and processo.returncode == -signal.SIGKILL:
        motivo = f"foi morto (provável estouro de {memoria} de memória)"
    return Resultado(caminho, processo.returncode == 0 and not motivo, saida, time.monotonic() - inicio, motivo, gravacao)


def rodar_todos(raiz, caminhos, opcoes):
    with ThreadPoolExecutor(max_workers=max(1, opcoes["paralelo"])) as grupo:
        futuros = [grupo.submit(rodar_modulo, raiz, c, opcoes["limite"]) for c in caminhos]
        for futuro in as_completed(futuros):
            yield futuro.result()
