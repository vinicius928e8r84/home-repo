import glob
import json
import os
import random
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time

Fail = None
crew = None

VEZES = 10
LIMITE_SEGUNDOS = 120
FOLGA_SEGUNDOS = 15
PI_DEMORA_SEGUNDOS = 8
ATE_A_PROXIMA_QUEDA = 5
MUDOS = ("lavish-axi", "gh", "ssh")
MUDO = "#!/bin/sh\nexit 1\n"
PI_DE_MENTIRA = """#!%s
import datetime, json, os, time
time.sleep(%d)
arquivo = os.path.join(os.environ["CREW_STATE_DIR"], "_chief", "chief.json")
os.makedirs(os.path.dirname(arquivo), exist_ok=True)
while True:
    agora = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with open(arquivo + ".novo", "w") as f:
        json.dump(dict(state="idle", turns=1, at=agora, beat=agora, pane=os.environ["HERDR_PANE_ID"], pid=os.getpid(), outcome=None), f)
    os.replace(arquivo + ".novo", arquivo)
    time.sleep(1)
"""


def ler(caminho):
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def pai(pid):
    campos = ler("/proc/%d/stat" % pid).rpartition(")")[2].split()
    return int(campos[1]) if len(campos) > 1 else None


def ler_unidade(texto):
    linhas = [linha.partition("=") for linha in texto.splitlines()]
    valores = {chave: valor for chave, _, valor in linhas if chave != "Environment"}
    ambiente = dict(shlex.split(valor.replace("%%", "%"))[0].split("=", 1) for chave, _, valor in linhas if chave == "Environment")
    argv = shlex.split(valores["ExecStart"].replace("%%", "%").replace("$$", "$"))
    return dict(argv=argv, ambiente=ambiente, pasta=valores["WorkingDirectory"].replace("%%", "%"),
                religar=float(valores["RestartSec"]) if valores["Restart"] == "always" else None)


class SemSystemd:
    nome = "um laço do drill que lê a unidade e religa como o systemd (o systemd não foi provado)"

    def __init__(self, texto, registro):
        self.unidade, self.registro = ler_unidade(texto), registro
        self.fim, self.processo = threading.Event(), None
        self.fio = threading.Thread(target=self.manter, daemon=True)

    def manter(self):
        limpo = {nome: os.environ[nome] for nome in ("HOME", "USER") if nome in os.environ}
        while not self.fim.is_set():
            with open(self.registro, "a", encoding="utf-8") as registro:
                self.processo = subprocess.Popen(self.unidade["argv"], cwd=self.unidade["pasta"], env=dict(limpo, **self.unidade["ambiente"]),
                                                 stdin=subprocess.DEVNULL, stdout=registro, stderr=registro)
            self.processo.wait()
            if self.unidade["religar"] is None or self.fim.wait(self.unidade["religar"]):
                return

    def ligar(self):
        self.fio.start()

    def desligar(self):
        self.fim.set()
        if self.processo and self.processo.poll() is None:
            self.processo.terminate()
        self.fio.join(30)


class ComSystemd:
    nome = "o systemd do usuário"

    def __init__(self, texto, _registro):
        self.servico = "time-vigia-drill-%d.service" % os.getpid()
        self.texto = texto
        self.caminho = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid(), "systemd", "user", self.servico)

    def systemctl(self, *args):
        return crew.run("drill", ["systemctl", "--user", *args])

    def ligar(self):
        os.makedirs(os.path.dirname(self.caminho), exist_ok=True)
        crew.write_text(self.caminho, self.texto)
        self.systemctl("daemon-reload")
        self.systemctl("start", self.servico)

    def desligar(self):
        if not os.path.exists(self.caminho):
            return
        try:
            self.systemctl("stop", self.servico)
        finally:
            os.remove(self.caminho)
            self.systemctl("daemon-reload")


class Prova:

    def __init__(self, a):
        self.base, self.a = crew.module("crew_drill").Drill(None), a
        self.manual, self.servico = None, None
        self.mais_vigias, self.olhadas, self.parar_de_olhar = 0, 0, threading.Event()

    def processos(self, *trecho):
        marca, achados = "CREW_STATE_DIR=" + self.base.estado, set()
        for pasta in glob.glob("/proc/[0-9]*"):
            argv = ler(os.path.join(pasta, "cmdline")).split("\0")
            nomes = [os.path.basename(parte) for parte in argv[:3]]
            if nomes[1:1 + len(trecho)] == list(trecho) and marca in ler(os.path.join(pasta, "environ")).split("\0"):
                achados.add(int(os.path.basename(pasta)))
        return {pid for pid in achados if pai(pid) not in achados}

    def vigias(self):
        return self.processos("crew.py", "watch")

    def chiefs(self):
        return self.processos("pi", "--session-id")

    def olhar(self):
        while not self.parar_de_olhar.wait(0.1):
            self.mais_vigias = max(self.mais_vigias, len(self.vigias()))
            self.olhadas += 1

    def batida(self):
        return crew.file_state(os.path.join(self.base.estado, "watch.heartbeat"))

    def estado(self):
        return crew.file_state(os.path.join(self.base.estado, "_chief", "chief.json"))

    def reaberturas(self):
        return ler(os.path.join(self.base.estado, "events.jsonl")).count('"chief_resumed"')

    def de_pe(self):
        vigia, chief = self.batida().get("pid"), self.estado().get("pid")
        certo = vigia in self.vigias() and self.chiefs() == {chief} and self.batida().get("chief") == self.estado().get("pane")
        return (vigia, chief) if certo else None

    def esperar_os_dois(self, limite):
        inicio = time.time()
        while time.time() - inicio < limite:
            if self.de_pe():
                return time.time() - inicio
            time.sleep(0.2)
        raise Fail("drill", "em %ds os dois não voltaram: Vigias %s, Chiefs %s; %s" % (limite, self.vigias(), self.chiefs(), self.registro()[-300:]))

    def registro(self):
        return ler(os.path.join(self.base.pasta, "vigia.log"))

    def matar_os_dois(self):
        pids = self.de_pe()
        if not pids:
            raise Fail("drill", "os dois não estavam de pé antes de matar")
        for pid in pids:
            os.kill(pid, signal.SIGKILL)
        if self.manual and self.manual.pid in pids:
            self.manual.wait(FOLGA_SEGUNDOS)

    def preparar(self):
        falsos = os.path.join(self.base.pasta, "bin")
        os.makedirs(falsos)
        for nome, corpo in (("pi", PI_DE_MENTIRA % (sys.executable, PI_DEMORA_SEGUNDOS)), *((mudo, MUDO) for mudo in MUDOS)):
            crew.write_text(os.path.join(falsos, nome), corpo)
            os.chmod(os.path.join(falsos, nome), 0o755)
        self.base.env.update(PATH=falsos + os.pathsep + self.base.env["PATH"], CREW_CHIEF_DIR=self.base.pasta)
        detalhe = self.base.preparar()
        self.base.parar_batida.set()
        self.base.herdr("pane", "run", self.base.env["HERDR_PANE_ID"], crew.module("crew_chief").COMANDO)
        self.base.esperar(lambda: self.estado().get("pid") in self.chiefs(), 30, "o Chief de mentira abrir")
        return detalhe

    def abrir_a_mao(self):
        argv = [sys.executable, os.path.join(crew.ROOT, "scripts", "crew.py"), "watch", "--chief", self.estado()["pane"], "--every", "5"]
        with open(os.path.join(self.base.pasta, "vigia.log"), "a", encoding="utf-8") as registro:
            self.manual = subprocess.Popen(argv, env=self.base.env, stdin=subprocess.DEVNULL, stdout=registro, stderr=registro)

    def sem_o_servico(self):
        self.abrir_a_mao()
        self.esperar_os_dois(30)
        self.matar_os_dois()
        time.sleep(self.a.limite)
        if self.vigias() or self.chiefs():
            raise Fail("drill", "sem o serviço alguém voltou: Vigias %s, Chiefs %s" % (self.vigias(), self.chiefs()))
        return "Vigia e Chief morreram juntos e, %ds depois, nenhum dos dois voltou" % self.a.limite

    def ligar_o_servico(self):
        texto = crew.module("crew_servico").unidade(self.base.env)
        self.servico = (SemSystemd if self.a.sem_systemd else ComSystemd)(texto, os.path.join(self.base.pasta, "vigia.log"))
        threading.Thread(target=self.olhar, daemon=True).start()
        self.servico.ligar()
        levou = self.esperar_os_dois(self.a.limite)
        [vigia] = self.vigias()
        if "HERDR_PANE_ID=" in ler("/proc/%d/environ" % vigia):
            raise Fail("drill", "o Vigia do serviço nasceu com HERDR_PANE_ID: a prova não vale")
        return "os dois voltaram em %.1fs, sem HERDR_PANE_ID; quem religa é %s" % (levou, self.servico.nome)

    def matar_varias_vezes(self):
        tempos, antes = [], self.reaberturas()
        for _ in range(self.a.vezes):
            time.sleep(random.uniform(0, ATE_A_PROXIMA_QUEDA))
            self.matar_os_dois()
            tempos.append(self.esperar_os_dois(self.a.limite))
        feitas = self.reaberturas() - antes
        if self.mais_vigias != 1 or feitas != self.a.vezes:
            raise Fail("drill", "%d Vigias ao mesmo tempo e %d reaberturas em %d quedas" % (self.mais_vigias, feitas, self.a.vezes))
        return "%d de %d vezes os dois voltaram, em %s s; em %d olhadas nunca houve mais de 1 Vigia, e o Chief foi reaberto %d vezes" % (
            len(tempos), self.a.vezes, ", ".join("%.1f" % t for t in tempos), self.olhadas, feitas)

    def matar_no_meio_da_reabertura(self):
        vigia, chief = self.de_pe()
        os.kill(chief, signal.SIGKILL)
        self.base.esperar(lambda: self.chiefs() - {chief}, self.a.limite, "o Vigia abrir o Pi novo")
        if self.estado().get("pid") != chief:
            raise Fail("drill", "o Pi novo já tinha subido: a prova não vale")
        os.kill(vigia, signal.SIGKILL)
        levou = self.esperar_os_dois(self.a.limite)
        time.sleep(FOLGA_SEGUNDOS)
        if not self.de_pe():
            raise Fail("drill", "a reabertura interrompida deixou os Chiefs %s" % self.chiefs())
        return "o Vigia morreu com o Pi novo ainda subindo; os dois ficaram de pé em %.1fs, com um Chief só" % levou

    def conviver(self):
        self.parar_de_olhar.set()
        do_servico = self.batida()["pid"]
        self.abrir_a_mao()
        self.manual.wait(30)
        if "already_running" not in self.registro() or self.batida()["pid"] != do_servico:
            raise Fail("drill", "o Vigia à mão não cedeu a vez ao serviço")
        self.trocar_pelo_manual(do_servico)
        time.sleep(FOLGA_SEGUNDOS)
        if self.batida()["pid"] != self.manual.pid or len(self.vigias()) != 2:
            raise Fail("drill", "o serviço não ficou esperando o Vigia à mão")
        self.matar_os_dois()
        return "com o serviço vigiando, o Vigia à mão saiu; com o Vigia à mão vigiando, o serviço esperou; mortos o Vigia à mão e o Chief, o serviço trouxe os dois em %.1fs" % (
            self.esperar_os_dois(self.a.limite))

    def trocar_pelo_manual(self, do_servico):
        os.kill(do_servico, signal.SIGKILL)
        self.abrir_a_mao()
        self.base.esperar(lambda: self.batida().get("pid") == self.manual.pid and len(self.vigias()) == 2, 30, "o Vigia à mão vigiar e o serviço voltar")

    def limpar(self):
        self.parar_de_olhar.set()
        try:
            if self.servico:
                self.servico.desligar()
        finally:
            for pid in self.vigias() | self.chiefs():
                os.kill(pid, signal.SIGKILL)
            if self.a.guardar:
                shutil.copy(os.path.join(self.base.pasta, "vigia.log"), self.a.guardar)
            self.base.limpar()


SEQUENCIA = (
    ("preparar a sessão descartável e um Chief de mentira", "preparar"),
    ("antes: sem o serviço, os dois caem e ninguém volta", "sem_o_servico"),
    ("ligar o serviço", "ligar_o_servico"),
    ("matar Vigia e Chief juntos, várias vezes seguidas", "matar_varias_vezes"),
    ("matar o Vigia no meio da reabertura do Chief", "matar_no_meio_da_reabertura"),
    ("conviver com um Vigia aberto à mão", "conviver"),
)


def drill(a):
    prova = Prova(a)
    try:
        for nome, metodo in SEQUENCIA:
            if not prova.base.passo(nome, getattr(prova, metodo)):
                break
    finally:
        prova.limpar()
    passos = prova.base.passos
    return dict(ok=len(passos) == len(SEQUENCIA) and all(p["ok"] for p in passos), sessao=prova.base.sessao, passos=passos)


def comando(a):
    if sys.platform != "linux":
        raise Fail("drill", "o drill do serviço lê /proc: rode numa máquina Linux")
    relatorio = drill(a)
    if not relatorio["ok"]:
        raise Fail("drill", json.dumps(relatorio["passos"], ensure_ascii=False))
    return relatorio


def registrar(sub):
    s = sub.add_parser("drill-servico", help="prove the Vigia's service with real processes in a disposable Herdr session and state: kill Vigia and Chief together, again and again, and check both come back with never two Vigias; the Chief is a fake Pi, so it costs nothing")
    s.add_argument("--vezes", type=int, default=VEZES)
    s.add_argument("--limite", type=int, default=LIMITE_SEGUNDOS, help="seconds the two have to come back")
    s.add_argument("--sem-systemd", action="store_true", help="where there is no user systemd: the drill itself reads the unit and restarts the Vigia")
    s.add_argument("--guardar", help="copy the Vigia's log to this file before cleaning up")
    s.set_defaults(fn=comando)
