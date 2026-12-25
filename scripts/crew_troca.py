import contextlib
import os
import time

Fail = None
crew = None

ESPERA_DA_TRAVA_SEGUNDOS = 1
SONDAGENS = 5
EM_ANDAMENTO = {
    "retomar": "a Retomada de %s já está em andamento em outro processo",
    "close": "o worker %s já está sendo fechado por outro processo",
}


def arquivo(nome, passo):
    return os.path.join(crew.STATE, nome, passo + ".lock")


def ocupado(nome, passo):
    caminho = arquivo(nome, passo)
    if not os.path.exists(caminho):
        return False
    with open(caminho, "a+b") as trava:
        for _ in range(SONDAGENS):
            if crew.module("crew_fila").tentar_travar(trava):
                return False
            time.sleep(0.02)
    return True


@contextlib.contextmanager
def trancado(nome, passo):
    limite = time.monotonic() + ESPERA_DA_TRAVA_SEGUNDOS
    with open(arquivo(nome, passo), "a+b") as trava:
        while not crew.module("crew_fila").tentar_travar(trava):
            if time.monotonic() > limite:
                raise Fail(passo, EM_ANDAMENTO[passo] % nome)
            time.sleep(0.05)
        yield


def fechado(nome):
    return bool(crew.file_state(crew.meta_path(nome)).get("closed")) or ocupado(nome, "close")


def em_troca(nome):
    return fechado(nome) or ocupado(nome, "retomar")


def meta_trancado(nome):
    return crew.module("crew_fila").trancar(crew.meta_path(nome), "meta", "o meta.json de %s está trancado" % nome)


def anotar_painel(meta, pane):
    with meta_trancado(meta["name"]):
        if fechado(meta["name"]):
            return False
        meta["pane"] = pane
        crew.write_meta(meta)
    return True


def derrubar(nome, force):
    with trancado(nome, "close"):
        with meta_trancado(nome):
            meta = crew.read_meta(nome)
        notas = crew.take_down(meta, force)
        meta["closed"] = crew.now()
        with meta_trancado(nome):
            crew.write_meta(meta)
    return meta, notas
