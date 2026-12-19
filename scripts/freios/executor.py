import json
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
from scripts.freios.rastro import PREFIXO_DO_COMANDO

RAIZ_DAS_FERRAMENTAS = PASTA.parents[1]
MEMORIA_MAXIMA = "2G"
LINHAS_DA_SAIDA = 40
ESPERA_DEPOIS_DE_MATAR = 5
PADRAO_DA_REDE = re.compile(r"^REDE_DO_FERRAMENTAL_IGNORADA = True$", re.MULTILINE)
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
    rastro: str = ""
    rastreado: bool = False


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


def ignora_rede_do_ferramental(raiz, caminho):
    try:
        return bool(PADRAO_DA_REDE.search(Path(raiz, caminho).read_text(encoding="utf-8", errors="replace")))
    except OSError:
        return False


def prefixo_de_contencao(memoria=MEMORIA_MAXIMA):
    nice = ["nice", "-n", "19"] if shutil.which("nice") else []
    if systemd_disponivel():
        return ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={memoria}", *nice]
    return nice


def strace_disponivel():
    if "strace" not in _SYSTEMD:
        executavel = shutil.which("strace")
        try:
            sonda = [executavel, "-f", "-qq", "-o", os.devnull, "true"] if executavel else None
            _SYSTEMD["strace"] = bool(sonda) and subprocess.run(sonda, capture_output=True, check=False, timeout=15).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            _SYSTEMD["strace"] = False
    return _SYSTEMD["strace"]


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


def rodar_modulo(raiz, caminho, limite, rastrear=False):
    pasta = tempfile.mkdtemp(prefix="freios-")
    gravacao = str(Path(pasta) / "gravacao.json")
    memoria = memoria_do_modulo(raiz, caminho)
    rastro = str(Path(pasta) / "rastro.txt")
    espia = ["strace", *PREFIXO_DO_COMANDO, "-o", rastro] if rastrear else []
    comando = [*prefixo_de_contencao(memoria), *espia, sys.executable, "-m", "scripts.freios.gravador", nome_do_modulo(caminho), gravacao, "unittest"]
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
    return Resultado(caminho, processo.returncode == 0 and not motivo, saida, time.monotonic() - inicio, motivo, gravacao, rastro, rastrear)


def _fez_subprocesso(resultado):
    try:
        return bool(json.loads(Path(resultado.gravacao).read_text(encoding="utf-8"))["subprocessos"])
    except (OSError, ValueError, KeyError):
        return False


def rodar_com_rastro(raiz, caminho, limite, rastrear):
    resultado = rodar_modulo(raiz, caminho, limite, rastrear and strace_disponivel())
    if resultado.rastreado and not resultado.passou:
        shutil.rmtree(os.path.dirname(resultado.gravacao), ignore_errors=True)
        sem_rastro = rodar_modulo(raiz, caminho, limite, False)
        sem_rastro.duracao += resultado.duracao
        return sem_rastro
    if resultado.passou and not resultado.rastreado and strace_disponivel() and _fez_subprocesso(resultado):
        shutil.rmtree(os.path.dirname(resultado.gravacao), ignore_errors=True)
        segundo = rodar_modulo(raiz, caminho, limite, True)
        segundo.duracao += resultado.duracao
        return segundo
    return resultado


def rodar_todos(raiz, caminhos, opcoes):
    rastrear = opcoes.get("rastrear", set())
    with ThreadPoolExecutor(max_workers=max(1, opcoes["paralelo"])) as grupo:
        futuros = [grupo.submit(rodar_com_rastro, raiz, c, opcoes["limite"], c in rastrear) for c in caminhos]
        for futuro in as_completed(futuros):
            yield futuro.result()
