import json
import os
import subprocess
from types import SimpleNamespace

import numpy as np

VARIAVEL = "VIDEO_WHISPER_PC"
PYTHON = os.environ.get("VIDEO_WHISPER_PC_PYTHON", r"%USERPROFILE%\video-venv\Scripts\python.exe")
CONEXAO_S = 2
LIMITE_S = 180
COMANDO = f'{PYTHON} -c "import sys;n=int(sys.stdin.buffer.readline());exec(sys.stdin.buffer.read(n))"'
ROTEIRO = r'''
import glob, json, os, sys
for p in glob.glob(os.path.join(sys.prefix, "Lib", "site-packages", "nvidia", "*", "bin")):
    os.add_dll_directory(p)
    os.environ["PATH"] = p + os.pathsep + os.environ["PATH"]
import numpy
from faster_whisper import WhisperModel
from huggingface_hub import snapshot_download
pedido = json.loads(sys.stdin.buffer.readline())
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


class MotorPC:
    def __init__(self, host, repositorio, revisao, carregar_local):
        self.host, self.repositorio, self.revisao, self.carregar_local, self.local, self.fora = host, repositorio, revisao, carregar_local, None, False

    def remoto(self, voz, opcoes):
        pedido = json.dumps({"repositorio": self.repositorio, "revisao": self.revisao, "opcoes": opcoes}).encode()
        pcm = np.rint(np.asarray(voz) * 32768).astype(np.int16).tobytes()
        saida = _ssh(self.host, COMANDO, b"%d\n" % len(ROTEIRO) + ROTEIRO + pedido + b"\n" + pcm, LIMITE_S)
        palavras = json.loads(saida.decode().rsplit("\n", 1)[1])
        palavras = [SimpleNamespace(start=a, end=b, word=c, probability=d) for a, b, c, d in palavras]
        return [SimpleNamespace(words=palavras)], None

    def transcribe(self, voz, **opcoes):
        try:
            if not self.fora:
                return self.remoto(voz, opcoes)
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            self.fora = True
        self.local = self.local or self.carregar_local()
        return self.local.transcribe(voz, **opcoes)


def escolher(repositorio, revisao, carregar_local):
    host = os.environ.get(VARIAVEL, "")
    if host and host != "0":
        return MotorPC(host, repositorio, revisao, carregar_local)
    return carregar_local()
