import contextlib
import os
import subprocess
import time
from collections import deque
from pathlib import Path
from typing import NamedTuple

import numpy as np

from scripts.video.conferir import medicao
from scripts.video.conferir.base import AVISO, FF, LIMITES, SEM, ErroDeConferencia, mmss

GRUPO = "piscada"
NOME = "nenhuma tela pisca: muda por um instante e volta"
TAXA = 30


class Limite(NamedTuple):
    cpu_s: float
    relogio_s: float


class Quadros:
    def __init__(self, processo, bytes_do_quadro):
        self.processo, self.bytes_do_quadro, self.acabou = processo, bytes_do_quadro, False

    def __iter__(self):
        return self

    def __next__(self):
        lido = self.processo.stdout.read(self.bytes_do_quadro)
        if len(lido) < self.bytes_do_quadro:
            self.acabou = True
            raise StopIteration
        return np.frombuffer(lido, np.uint8).astype(np.int16)


@contextlib.contextmanager
def abrir(video):
    lim = LIMITES["piscada"]
    largura, altura = lim["largura"], lim["altura"]
    cmd = [*FF, "-i", str(video), "-an", "-vf", f"fps={TAXA},scale={largura}:{altura}", "-pix_fmt", "gray", "-f", "rawvideo", "-"]
    quadros = Quadros(subprocess.Popen(cmd, stdout=subprocess.PIPE), largura * altura)
    try:
        yield quadros
    finally:
        if not quadros.acabou:
            quadros.processo.kill()
        quadros.processo.stdout.close()
        saiu = quadros.processo.wait()
    if quadros.acabou and saiu:
        raise ErroDeConferencia(f"o ffmpeg não leu {video} inteiro (saiu com {saiu}); as piscadas não foram medidas")


FRACAO_DO_ORCAMENTO = 0.9


def limite_do(duracao):
    lim = LIMITES["piscada"]
    cpu = medicao.limite_de(medicao.carregar(), "piscada.conferir_piscada", duracao)["cpu_s"]
    return Limite(cpu * FRACAO_DO_ORCAMENTO, max(lim["relogio_s"], lim["relogio_por_s"] * duracao))


def gasto_do(quadros):
    try:
        campos = Path(f"/proc/{quadros.processo.pid}/stat").read_text(encoding="utf-8").rpartition(")")[2].split()
    except OSError:
        return medicao.cpu_s()
    return medicao.cpu_s() + sum(map(int, campos[11:13])) / os.sysconf("SC_CLK_TCK")


class AteOLimite:
    def __init__(self, quadros, limite):
        self.quadros, self.limite, self.lidos, self.parou = quadros, limite, 0, False
        self.cpu, self.inicio = gasto_do(quadros), time.monotonic()

    def __iter__(self):
        for q in self.quadros:
            self.lidos += 1
            yield q
            if self.lidos % TAXA == 0 and self.passou():
                self.parou = True
                return

    def passou(self):
        return gasto_do(self.quadros) - self.cpu >= self.limite.cpu_s or time.monotonic() - self.inicio >= self.limite.relogio_s


def diferenca(a, b):
    return float(np.abs(a - b).mean())


def quadros_ate_voltar(janela):
    lim = LIMITES["piscada"]
    antes, novo = janela[0], janela[1]
    if diferenca(antes, novo) <= lim["muda"]:
        return 0
    for k in range(2, len(janela)):
        if diferenca(antes, janela[k]) < lim["volta"] and diferenca(novo, janela[k]) > lim["muda"]:
            return k - 1
    return 0


def piscadas(quadros):
    lim = LIMITES["piscada"]
    quadros, janela, i, achadas = iter(quadros), deque(), 1, []
    while True:
        while len(janela) < lim["quadros"] + 2 and (q := next(quadros, None)) is not None:
            janela.append(q)
        if len(janela) < 3:
            return achadas
        dura = quadros_ate_voltar(janela)
        if dura:
            achadas.append((i, dura))
        for _ in range(dura + 1):
            janela.popleft()
        i += dura + 1


def conferir_piscada(c):
    duracao = c.duracao()
    limite = limite_do(duracao)
    with abrir(c.video) as quadros:
        lidos = AteOLimite(quadros, limite)
        achados = [f"{mmss(i / TAXA)}: a tela muda por {n} quadro{'s' if n > 1 else ''} e volta" for i, n in piscadas(lidos)]
    if not lidos.parou:
        c.rel.aviso(GRUPO, NOME, achados, f"nenhuma tela que muda e volta em até {LIMITES['piscada']['quadros']} quadros")
        return
    parcial = f"leu só até {mmss(lidos.lidos / TAXA)} de {mmss(duracao)} e parou no limite ({limite.cpu_s:.0f} s de CPU ou {limite.relogio_s:.0f} s de relógio); dali em diante ninguém conferiu"
    c.rel.anotar(GRUPO, NOME, (AVISO, f"{len(achados)} aviso(s); {parcial}", achados) if achados else (SEM, f"nada até ali, mas {parcial}", ()))
