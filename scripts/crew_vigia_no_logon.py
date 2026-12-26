import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crew

TAREFA = "crew-vigia-no-logon"
SEM_JANELA = 0x08000000
GRUPO_NOVO = 0x00000200
ESPERA_DO_SERVIDOR = 30
ESPERA_DO_VIGIA = 60


def anotar(texto):
    os.makedirs(crew.STATE, exist_ok=True)
    with open(os.path.join(crew.STATE, "boot-vigia.log"), "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (crew.now(), texto))


def servidor_no_ar():
    try:
        return json.loads(crew.run("vigia", ["herdr", "status", "server", "--json"])).get("running") is True
    except (crew.Fail, ValueError):
        return False


def esperar(pronto, segundos):
    fim = time.time() + segundos
    while time.time() < fim:
        if pronto():
            return True
        time.sleep(1)
    return pronto()


def ligar():
    os.environ["HERDR_ENV"] = "1"
    if crew.watcher_holds_lock():
        return "o Vigia já estava vivo: nada a fazer"
    if not servidor_no_ar():
        doctor = crew.module("crew_doctor")
        if doctor.restore_ligado(crew.file_text(doctor.config_do_herdr())):
            return "não liguei: o Herdr está fora e o restore de agentes está ligado, subir o servidor reabriria agentes"
        subprocess.Popen(["herdr", "server"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SEM_JANELA | GRUPO_NOVO)
        if not esperar(servidor_no_ar, ESPERA_DO_SERVIDOR):
            return "não liguei: o servidor do Herdr não respondeu em %d s" % ESPERA_DO_SERVIDOR
    painel = crew.module("crew_frota").iniciar_vigia()
    if not esperar(crew.watcher_holds_lock, ESPERA_DO_VIGIA):
        return "abri a aba %s, mas o Vigia não ficou vivo em %d s" % (painel, ESPERA_DO_VIGIA)
    return "Vigia ligado na aba %s" % painel


def esconder():
    python = os.path.join(os.path.dirname(sys.executable), "python.exe")
    subprocess.Popen([python, os.path.abspath(__file__), "--ligar"], creationflags=SEM_JANELA | GRUPO_NOVO)


def instalar():
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    dono = "%s\\%s" % (os.environ["USERDOMAIN"], os.environ["USERNAME"])
    comando = subprocess.list2cmdline([pythonw, os.path.abspath(__file__)])
    crew.run("tarefa", ["schtasks", "/create", "/f", "/tn", TAREFA, "/sc", "onlogon", "/ru", dono, "/it", "/rl", "limited", "/tr", comando])


def desfazer():
    crew.run("tarefa", ["schtasks", "/delete", "/f", "/tn", TAREFA])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="crew_vigia_no_logon.py")
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("--ligar", action="store_true", help="liga o Vigia agora, se ele não estiver vivo")
    modo.add_argument("--instalar", action="store_true", help="cria a tarefa de logon (só com o sim do dono)")
    modo.add_argument("--desfazer", action="store_true", help="apaga a tarefa de logon")
    a = parser.parse_args(argv)
    if os.name != "nt":
        parser.error("só no Windows")
    if a.instalar:
        instalar()
    elif a.desfazer:
        desfazer()
    elif a.ligar:
        try:
            anotar(ligar())
        except Exception as e:
            anotar("falhou: %s: %s" % (type(e).__name__, getattr(e, "error", e)))
            raise
    else:
        esconder()


if __name__ == "__main__":
    main()
