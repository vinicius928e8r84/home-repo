import datetime
import json
import os
import re
import signal
import subprocess
import threading
import time

Fail = None
crew = None

PULSO_SEGUNDOS = 5
TRAVADO_MINUTOS = 10
SOLTAR_A_TRAVA_SEGUNDOS = 15


def instante(segundos):
    return datetime.datetime.fromtimestamp(segundos).astimezone().isoformat(timespec="seconds")


class Coracao:
    def __init__(self, chief):
        self.chief, self.volta = chief, None
        self.trava, self.fim = threading.Lock(), threading.Event()
        self.fio = threading.Thread(target=self.pulsar, daemon=True)

    def __enter__(self):
        self.fio.start()
        return self

    def __exit__(self, *erro):
        self.fim.set()
        self.fio.join()

    def bater(self, chief):
        with self.trava:
            self.chief, self.volta = chief, time.time()
            self.escrever()

    def pulsar(self):
        while not self.fim.wait(PULSO_SEGUNDOS):
            with self.trava:
                if not self.fim.is_set() and self.volta and time.time() - self.volta < TRAVADO_MINUTOS * 60:
                    self.escrever()

    def escrever(self):
        os.makedirs(crew.STATE, exist_ok=True)
        with open(crew.HEARTBEAT, "w") as f:
            f.write(json.dumps(dict(at=crew.now(), pid=os.getpid(), chief=self.chief, volta=instante(self.volta))))

    def calar(self):
        self.fim.set()
        with self.trava:
            os.remove(crew.HEARTBEAT)


def ultima_batida():
    try:
        return json.loads(crew.file_text(crew.HEARTBEAT) or "{}")
    except ValueError:
        return {}


def parado_ha(batida, agora):
    marca = crew.module("crew_causa").instante(batida.get("volta") or batida.get("at"))
    return (agora - marca).total_seconds() if marca else float("inf")


def linha_de_comando(pid):
    if os.name == "nt":
        argv = ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Process -Filter 'ProcessId=%d').CommandLine" % pid]
        return subprocess.run(argv, capture_output=True, text=True, errors="replace", creationflags=0x08000000).stdout
    return subprocess.run(["ps", "-o", "args=", "-p", str(pid)], capture_output=True, text=True, errors="replace").stdout


def e_o_vigia(pid):
    return bool(re.search(r"crew\.py\W+watch\b", linha_de_comando(pid)))


def matar(pid):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=0x08000000)
    else:
        os.kill(pid, signal.SIGKILL)


def registrar(evento):
    os.makedirs(crew.STATE, exist_ok=True)
    with open(os.path.join(crew.STATE, "watch.log"), "a", encoding="utf-8") as log:
        log.write(json.dumps(dict(evento, at=crew.now()), ensure_ascii=False) + "\n")


def derrubar_travado(pid, parado):
    matar(pid)
    limite = crew.time.time() + SOLTAR_A_TRAVA_SEGUNDOS
    while crew.watcher_holds_lock():
        if crew.time.time() > limite:
            raise Fail("guard", "killed the stuck watcher (pid %d) but watch.lock is still held after %ds" % (pid, SOLTAR_A_TRAVA_SEGUNDOS))
        crew.time.sleep(0.5)
    registrar(dict(kind="watcher_killed", pid=pid, stuck_minutes=int(parado // 60)))


def ha_trabalho():
    return crew.workers() or crew.module("crew_avise").fichas() or crew.module("crew_mesclar").pedidos() or crew.module("crew_fila").pendentes()


def guardar(espera, agora=None):
    if not (ha_trabalho() or crew.module("crew_frota").abertos_nas_maquinas()) or crew.watcher_alive():
        return dict(ok=True, revived=False)
    batida = ultima_batida()
    pid = batida.get("pid")
    morto = None
    if pid and e_o_vigia(pid):
        parado = parado_ha(batida, agora or datetime.datetime.now().astimezone())
        if parado < TRAVADO_MINUTOS * 60:
            return dict(ok=True, revived=False, note="the watcher (pid %d) is alive and finished a step %ds ago: waiting for it" % (pid, parado))
        if crew.watcher_holds_lock():
            derrubar_travado(pid, parado)
            morto = pid
    if crew.watcher_holds_lock():
        return dict(ok=True, revived=False, note="a watcher holds watch.lock: it is busy in a long round, not dead")
    crew.start_watcher(crew.my_pane("guard"))
    limite = crew.time.time() + espera
    while not crew.watcher_alive():
        if crew.time.time() > limite:
            raise Fail("guard", "the watcher was started but wrote no heartbeat in %ds; see %s" % (espera, crew.posix(os.path.join(crew.STATE, "watch.log"))))
        crew.time.sleep(0.5)
    return dict(ok=True, revived=True, **(dict(killed_stuck=morto) if morto else {}))
