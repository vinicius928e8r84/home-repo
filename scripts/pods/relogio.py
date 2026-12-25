import getpass
import os
import subprocess
import sys

import base

ARQUIVOS = ("pods.py", "api.py", "base.py", "cerca.py", "escada.py", "fila_dos_pods.py", "relogio.py", "rodar.py", "trabalho.py", "olhar.py", "vigia.py", "inicio.sh", "instalar.sh", "servidor.sh", "so_meu.py", "ambiente.sh", "cercado.sh")
RELOGIOS = (("pods-da-noite", "andar", 540, "00"), ("pods-morte", "matar", 55, "00/20"), ("pods-vigia", "vigiar", 50, "00/15"))


def systemctl(*args, exigir=True):
    return subprocess.run(["systemctl", "--user", *args], check=exigir).returncode == 0


def ligar_o_relogio():
    copia = base.caminho("codigo")
    os.makedirs(copia, exist_ok=True)
    for nome in ARQUIVOS if os.path.realpath(copia) != base.AQUI else ():
        with open(os.path.join(base.AQUI, nome), encoding="utf-8") as origem, open(os.path.join(copia, nome), "w", encoding="utf-8") as destino:
            destino.write(origem.read())
    if os.environ.get("PODS_SEM_RELOGIO"):
        return
    ambiente = "".join('Environment="%s=%s"\n' % (k, v) for k, v in os.environ.items() if k.startswith(("PODS_", "CREW_")) or k == "PATH")
    pasta = os.path.expanduser("~/.config/systemd/user")
    for unidade, comando, prazo, segundo in RELOGIOS:
        with open(os.path.join(pasta, unidade + ".service"), "w", encoding="utf-8") as f:
            f.write("[Service]\nType=oneshot\nTimeoutStartSec=%d\n%sExecStart=%s %s %s\n"
                    % (prazo, ambiente, sys.executable, os.path.join(copia, "pods.py"), comando))
        with open(os.path.join(pasta, unidade + ".timer"), "w", encoding="utf-8") as f:
            f.write("[Timer]\nOnCalendar=*-*-* *:*:%s\nAccuracySec=1s\nPersistent=true\n[Install]\nWantedBy=timers.target\n" % segundo)
    systemctl("daemon-reload")
    for unidade, *_ in RELOGIOS:
        systemctl("enable", "--now", unidade + ".timer")
    fica = subprocess.run(["loginctl", "show-user", getpass.getuser(), "-p", "Linger", "--value"], capture_output=True, text=True, check=False).stdout.strip()
    if fica != "yes" or not all(systemctl("is-active", "--quiet", unidade + ".timer", exigir=False) for unidade, *_ in RELOGIOS):
        raise SystemExit("recusado: o relógio que apaga as máquinas não está garantido")


def desligar_o_relogio():
    if not os.environ.get("PODS_SEM_RELOGIO"):
        for unidade, *_ in RELOGIOS:
            systemctl("disable", "--now", "--no-block", unidade + ".timer", exigir=False)
