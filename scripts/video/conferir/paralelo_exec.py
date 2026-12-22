import os
import shutil
import signal
import subprocess
import threading
import time
from collections import namedtuple
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from scripts.video.conferir import medicao
from scripts.video.conferir.base import ErroDeConferencia
from scripts.video.conferir.paralelo_plano import mem_em_mb

RESERVA_MB = 1024
CGROUP_RAIZ = Path("/sys/fs/cgroup")
MARGEM_DO_PAI_MB = 64
PISO_MB = 64
PROVAS_DE_OOM = (["systemctl", "--user", "show", "{}", "-p", "Result", "--value"], ["journalctl", "--user", "-u", "{}", "--no-pager", "-o", "cat"])
SINAIS_DE_OOM = ("oom-kill", "killed by the oom killer")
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


def mortes_por_memoria(pasta):
    try:
        for linha in (Path(pasta) / "memory.events").read_text().splitlines():
            nome, _, valor = linha.partition(" ")
            if nome == "oom_kill":
                return int(valor)
    except (OSError, ValueError):
        pass
    return 0


def systemd_diz_oom(unidade, rodar=subprocess.run):
    if not unidade:
        return False
    nome = f"{unidade}.scope"
    for comando in PROVAS_DE_OOM:
        try:
            feito = rodar([nome if a == "{}" else a for a in comando], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, check=False)
        except (OSError, subprocess.SubprocessError):
            continue
        if any(s in feito.stdout.decode("utf-8", "replace").lower() for s in SINAIS_DE_OOM):
            rodar(["systemctl", "--user", "reset-failed", nome], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            return True
    return False


def folga_do_pai_mb():
    pasta, folgas = cgroup_do(os.getpid()), []
    while pasta is not None and pasta != CGROUP_RAIZ and CGROUP_RAIZ in pasta.parents:
        try:
            teto = (pasta / "memory.max").read_text().strip()
            folgas += [] if teto == "max" else [int(teto) // (1024 * 1024) - ler_mb(pasta / "memory.current")]
        except (OSError, ValueError):
            pass
        pasta = pasta.parent
    return min(folgas) if folgas else None


def limite_sob_o_pai(texto, folga_mb):
    if folga_mb is None:
        return texto
    return f"{min(mem_em_mb(texto), max(folga_mb - MARGEM_DO_PAI_MB, PISO_MB))}M"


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
        self.unidade = next((a[len("--unit="):] for a in prefixo if a.startswith("--unit=")), None)
        self.limite = next((a.split("=", 1)[1] for a in prefixo if a.startswith("MemoryMax=")), None)
        self.mortes_por_memoria = 0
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
        self.mortes_por_memoria = max(self.mortes_por_memoria, mortes_por_memoria(pasta))
        return ler_mb(pasta / "memory.current")

    def poll(self):
        self.uso_mb()
        codigo = self.p.poll()
        if codigo is not None and self.fim is None:
            self.fim = time.monotonic()
            self.arquivo_de_erros.close()
        return codigo

    def faltou_memoria(self):
        return self.mortes_por_memoria > 0 or systemd_diz_oom(self.unidade)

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


def prefixo_do_scope(job, ligado, unidade=None, mem=None):
    nome = [f"--unit={unidade}"] if unidade else []
    return ["systemd-run", "--user", "--scope", "-q", *nome, "-p", f"MemoryMax={mem or job.mem}", "-p", "OOMPolicy=continue"] if ligado else []


def comando_do_job(job, base, python, scope):
    app = [python, "-m", "scripts.video", *base, "--so", ",".join(job.so), "--fase", job.fase, "--paralelo", "1"]
    return [*scope, "nice", "-n", "19"], app


def grupos_de(job):
    return "+".join(job.so) or "todos"


def motivo(codigo, h=None, job=None):
    if h is not None and h.faltou_memoria():
        return medicao.sem_memoria(grupos_de(job), codigo, h.em_curso, h.limite or job.mem)
    if codigo in medicao.MORTE_POR_MEMORIA:
        return f"morreu com código {codigo} (parece falta de memória, mas nem o cgroup nem o journal registraram oom-kill)"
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
                raise ErroDeConferencia(f"o grupo {grupos_de(job)} ({nome}) {motivo(codigo, h, job)}: {' '.join(h.ultimas_linhas())}")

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


def encerrar_por_sinal(numero, _quadro):
    raise KeyboardInterrupt(f"sinal {numero}")


def executar(jobs, limite, iniciar, ambiente=None):
    agenda = Agenda(jobs, iniciar, ambiente or Ambiente())
    antigo = signal.signal(signal.SIGTERM, encerrar_por_sinal) if threading.current_thread() is threading.main_thread() else None
    try:
        return agenda.rodar(limite)
    finally:
        abortar(agenda.rodando)
        if antigo is not None:
            signal.signal(signal.SIGTERM, antigo)


def com_systemd():
    return shutil.which("systemd-run") is not None
