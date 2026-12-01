import datetime
import json
import os
import threading
import time

Fail = None
crew = None

PULSO_SEGUNDOS = 5
TRAVADO_MINUTOS = 10


def instante(segundos):
    return datetime.datetime.fromtimestamp(segundos).astimezone().isoformat(timespec="seconds")


class Coracao:
    def __init__(self, chief):
        self.chief, self.volta = chief, time.time()
        self.trava, self.fim = threading.Lock(), threading.Event()
        self.fio = threading.Thread(target=self.pulsar, daemon=True)

    def __enter__(self):
        self.bater(self.chief)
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
                if not self.fim.is_set() and time.time() - self.volta < TRAVADO_MINUTOS * 60:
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


def guardar(espera, vivo=None, agora=None):
    if not (crew.workers() or crew.module("crew_frota").abertos_nas_maquinas()) or crew.watcher_alive():
        return dict(ok=True, revived=False)
    batida = ultima_batida()
    pid = batida.get("pid")
    if pid and (vivo or crew.module("crew_causa").vivo)(pid):
        parado = parado_ha(batida, agora or datetime.datetime.now().astimezone())
        if parado < TRAVADO_MINUTOS * 60:
            return dict(ok=True, revived=False, note="the watcher (pid %d) is alive and finished a step %ds ago: waiting for it" % (pid, parado))
        if crew.watcher_holds_lock():
            raise Fail("guard", "the watcher (pid %d) holds watch.lock but has not finished a step for %d min: it is stuck; end it "
                                "(taskkill /PID %d /F) and the next guard restarts it" % (pid, parado // 60, pid))
    if crew.watcher_holds_lock():
        return dict(ok=True, revived=False, note="a watcher holds watch.lock: it is busy in a long round, not dead")
    crew.start_watcher(crew.my_pane("guard"))
    limite = crew.time.time() + espera
    while not crew.watcher_alive():
        if crew.time.time() > limite:
            raise Fail("guard", "the watcher was started but wrote no heartbeat in %ds; see %s" % (espera, crew.posix(os.path.join(crew.STATE, "watch.log"))))
        crew.time.sleep(0.5)
    return dict(ok=True, revived=True)
