import os
import shutil
import signal
import subprocess
import time
from collections import namedtuple
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from scripts.video.conferir import medicao
from scripts.video.conferir.base import ErroDeConferencia
from scripts.video.conferir.paralelo_plano import mem_em_mb

RESERVA_MB = 1024
CARGA_POR_NUCLEO = 2.0
INTERVALO_S = 0.5


def memoria_livre_mb():
    for linha in Path("/proc/meminfo").read_text().splitlines():
        if linha.startswith("MemAvailable:"):
            return int(linha.split()[1]) // 1024
    return 0


def carga_do_sistema():
    return os.getloadavg()[0]


Folga = namedtuple("Folga", "livre_mb carga nucleos")


def folga_do_sistema():
    return Folga(memoria_livre_mb(), carga_do_sistema(), os.cpu_count() or 1)


def pode_iniciar(job, rodando, folga, limite):
    if not rodando:
        return True
    if len(rodando) >= limite or folga.carga > CARGA_POR_NUCLEO * folga.nucleos:
        return False
    a_crescer = sum(max(mem_em_mb(j.mem) - h.uso_mb(), 0) for j, h in rodando.values())
    return folga.livre_mb - a_crescer >= mem_em_mb(job.mem) + RESERVA_MB


def cgroup_do(pid):
    try:
        linha = Path(f"/proc/{pid}/cgroup").read_text().strip().splitlines()[-1]
    except OSError:
        return None
    return Path("/sys/fs/cgroup") / linha.split("::", 1)[-1].lstrip("/")


def ler_mb(arquivo):
    try:
        return int(Path(arquivo).read_text()) // (1024 * 1024)
    except (OSError, ValueError):
        return 0


def matar_grupo(pid):
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass


class Processo:
    def __init__(self, job, prefixo, app, pasta):
        self.job = job
        self.saida = os.path.join(pasta, f"{job.nome}.json")
        self.tempo = os.path.join(pasta, f"{job.nome}.time")
        self.erros = os.path.join(pasta, f"{job.nome}.err")
        self.medidas = os.path.join(pasta, f"{job.nome}.medidas.json")
        self.em_curso = os.path.join(pasta, f"{job.nome}.em-curso")
        comando = [*prefixo, "/usr/bin/time", "-f", "%e %M", "-o", self.tempo, *app, "--saida", self.saida, "--medidas", self.medidas]
        self.inicio = time.monotonic()
        self.arquivo_de_erros = open(self.erros, "wb")
        self.p = subprocess.Popen(comando, stdout=subprocess.DEVNULL, stderr=self.arquivo_de_erros, start_new_session=True, env={**os.environ, medicao.VARIAVEL: self.em_curso})
        self.pico_mb = 0
        self.fim = None

    def uso_mb(self):
        pasta = cgroup_do(self.p.pid)
        if pasta is None or pasta == cgroup_do(os.getpid()):
            return 0
        self.pico_mb = max(self.pico_mb, ler_mb(pasta / "memory.peak"))
        return ler_mb(pasta / "memory.current")

    def poll(self):
        self.uso_mb()
        codigo = self.p.poll()
        if codigo is not None and self.fim is None:
            self.fim = time.monotonic()
            self.arquivo_de_erros.close()
        return codigo

    def parar(self):
        if self.p.poll() is None:
            matar_grupo(self.p.pid)
        self.p.wait()
        self.arquivo_de_erros.close()

    def resumo(self):
        segundos, kb = self.fim - self.inicio, 0
        try:
            _, kb = (float(v) for v in Path(self.tempo).read_text().splitlines()[-1].split())
        except (OSError, ValueError):
            pass
        return {"job": self.job.nome, "grupos": list(self.job.so), "fase": self.job.fase, "segundos": round(segundos, 1), "pico_rss_mb": round(kb / 1024), "pico_cgroup_mb": self.pico_mb}

    def ultimas_linhas(self):
        try:
            return Path(self.erros).read_text(errors="replace").strip().splitlines()[-1:]
        except (OSError, IndexError):
            return []


def comando_do_job(job, base, python, com_scope):
    scope = ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={job.mem}"] if com_scope else []
    app = [python, "-m", "scripts.video", *base, "--so", ",".join(job.so), "--fase", job.fase, "--paralelo", "1"]
    return [*scope, "nice", "-n", "19"], app


def motivo(codigo, h=None, job=None):
    if codigo in medicao.MORTE_POR_MEMORIA:
        return medicao.sem_memoria("+".join(job.so), codigo, getattr(h, "em_curso", None), job.mem)
    return f"terminou com código {codigo}"


def abortar(rodando):
    for _, h in rodando.values():
        h.parar()


@dataclass
class Ambiente:
    sistema: object = folga_do_sistema
    dormir: object = time.sleep
    medidas: Optional[dict] = None


class Agenda:
    def __init__(self, jobs, iniciar, ambiente):
        self.pendentes, self.rodando, self.feitos = list(jobs), {}, {}
        self.iniciar, self.amb = iniciar, ambiente

    def colher(self):
        for nome, (job, h) in list(self.rodando.items()):
            codigo = h.poll()
            if codigo is None:
                continue
            del self.rodando[nome]
            self.feitos[nome] = h
            if codigo not in (0, 1):
                abortar(self.rodando)
                raise ErroDeConferencia(f"o grupo {'+'.join(job.so)} ({nome}) {motivo(codigo, h, job)}: {' '.join(h.ultimas_linhas())}")

    def disparar(self, limite):
        folga = self.amb.sistema()
        for job in [j for j in self.pendentes if all(d in self.feitos for d in j.deps)]:
            if not pode_iniciar(job, self.rodando, folga, limite):
                break
            self.rodando[job.nome] = (job, self.iniciar(job))
            self.pendentes.remove(job)
            folga = self.amb.sistema()

    def medir(self):
        if self.amb.medidas is not None:
            soma = sum(h.uso_mb() for _, h in self.rodando.values())
            self.amb.medidas["pico_total_mb"] = max(self.amb.medidas.get("pico_total_mb", 0), soma)

    def rodar(self, limite):
        while self.pendentes or self.rodando:
            self.colher()
            self.medir()
            self.disparar(limite)
            if self.pendentes and not self.rodando:
                raise ErroDeConferencia(f"jobs sem como começar: {[j.nome for j in self.pendentes]}")
            if self.rodando:
                self.amb.dormir(INTERVALO_S)
        return self.feitos


def executar(jobs, limite, iniciar, ambiente=None):
    return Agenda(jobs, iniciar, ambiente or Ambiente()).rodar(limite)


def com_systemd():
    return shutil.which("systemd-run") is not None
