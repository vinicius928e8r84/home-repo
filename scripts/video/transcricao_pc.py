import json
import os
import subprocess
import sys
from types import SimpleNamespace

import numpy as np

VARIAVEL = "VIDEO_WHISPER_PC"
HOST_PADRAO = "windows-pc"
PYTHON = os.environ.get("VIDEO_WHISPER_PC_PYTHON", r"%USERPROFILE%\video-venv\Scripts\python.exe")
CONEXAO_S = 2
LIMITE_S = 180
SONDA_S = 10
PERFIL_PC = "cuda-float16"
estado = {}
COMANDO = f'{PYTHON} -c "import sys;n=int(sys.stdin.buffer.readline());exec(sys.stdin.buffer.read(n))"'
ROTEIRO = r'''
import glob, json, os, sys
for p in glob.glob(os.path.join(sys.prefix, "Lib", "site-packages", "nvidia", "*", "bin")):
    os.add_dll_directory(p)
    os.environ["PATH"] = p + os.pathsep + os.environ["PATH"]
import numpy, threading
from faster_whisper import WhisperModel
from huggingface_hub import snapshot_download
pedido = json.loads(sys.stdin.buffer.readline())
relogio = threading.Timer(pedido["prazo"], os._exit, [3])
relogio.daemon = True
relogio.start()
voz = numpy.frombuffer(sys.stdin.buffer.read(), dtype=numpy.int16).astype(numpy.float32) / 32768
motor = WhisperModel(snapshot_download(pedido["repositorio"], revision=pedido["revisao"], allow_patterns=["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]), device="cuda", compute_type="float16")
segmentos, _ = motor.transcribe(voz, **pedido["opcoes"])
palavras = [[p.start, p.end, p.word, p.probability] for s in segmentos for p in (s.words or [])]
sys.stdout.write("\n" + json.dumps(palavras))
'''.encode()


def _ssh(host, comando, entrada, limite):
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={CONEXAO_S}", host, comando],
        input=entrada, capture_output=True, timeout=limite, check=True,
    ).stdout


class ErroDoPC(Exception):
    pass


def ligado():
    host = os.environ.get(VARIAVEL, "")
    if not host or host == "0" or estado.get("desligado"):
        return False
    if "sondado" not in estado:
        try:
            _ssh(host, "echo ok", b"", SONDA_S)
            estado["sondado"] = True
        except (OSError, subprocess.SubprocessError):
            estado["desligado"] = True
    return not estado.get("desligado")


def _em_teste():
    principal = sys.modules.get("__main__")
    arquivo = os.path.basename(getattr(principal, "__file__", None) or "")
    return getattr(principal, "__package__", None) in ("unittest", "pytest") or arquivo.startswith("test_")


def ambiente_padrao(env=None):
    atual = os.environ if env is None else env
    if VARIAVEL in atual or atual.get("CI") or atual.get("PYTEST_CURRENT_TEST") or _em_teste():
        return atual
    return {**atual, VARIAVEL: HOST_PADRAO}


def perfil(compute_type):
    return PERFIL_PC if ligado() else f"cpu-{compute_type}"


class MotorAnotado:
    def __init__(self, motor, usados):
        self.motor, self.usados = motor, usados

    def __getattr__(self, nome):
        return getattr(self.motor, nome)

    def transcribe(self, voz, **opcoes):
        feito = self.motor.transcribe(voz, **opcoes)
        self.usados.append("pc" if isinstance(self.motor, MotorPC) else "cpu")
        return feito


def origem(usados):
    if not usados:
        return "nenhuma (palavras das gravações ou do cache)"
    if "pc" in usados:
        return f"pc ({os.environ.get(VARIAVEL, HOST_PADRAO)}, {PERFIL_PC})"
    return "cpu"


class MotorPC:
    def __init__(self, host, repositorio, revisao):
        self.host, self.repositorio, self.revisao = host, repositorio, revisao

    def remoto(self, voz, opcoes):
        pedido = json.dumps({"repositorio": self.repositorio, "revisao": self.revisao, "opcoes": opcoes, "prazo": LIMITE_S - 15}).encode()
        pcm = np.rint(np.asarray(voz) * 32768).astype(np.int16).tobytes()
        saida = _ssh(self.host, COMANDO, b"%d\n" % len(ROTEIRO) + ROTEIRO + pedido + b"\n" + pcm, LIMITE_S)
        palavras = json.loads(saida.decode().rsplit("\n", 1)[1])
        palavras = [SimpleNamespace(start=a, end=b, word=c, probability=d) for a, b, c, d in palavras]
        return [SimpleNamespace(words=palavras)], None

    def transcribe(self, voz, **opcoes):
        try:
            return self.remoto(voz, opcoes)
        except (OSError, subprocess.SubprocessError, ValueError, IndexError, TypeError) as erro:
            estado["desligado"] = True
            raise ErroDoPC(f"o PC falhou ({erro}); a conferência refaz na VPS") from erro


def com_volta(fazer):
    try:
        return fazer()
    except ErroDoPC:
        return fazer()


def escolher(repositorio, revisao, carregar_local):
    if ligado():
        return MotorPC(os.environ[VARIAVEL], repositorio, revisao)
    return carregar_local()
