#!/usr/bin/env python3
import os
import subprocess
import sys

PROCURA = {"pkill": "/usr/bin/pgrep", "killall": "/usr/bin/pgrep"}
SINAIS = ("-s", "--signal")


def ler(pid, nome):
    try:
        with open("/proc/%s/%s" % (pid, nome), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def agente(pid):
    return next((v[16:] for v in ler(pid, "environ").split("\0") if v.startswith("CREW_AGENT_NAME=")), "")


def ancestrais():
    achados, pid = set(), str(os.getpid())
    while pid not in ("", "0", "1"):
        achados.add(pid)
        pid = (ler(pid, "stat").rpartition(")")[2].split() + ["", ""])[1]
    return achados


def separar(argumentos):
    sinal, resto = "TERM", []
    fila = list(argumentos)
    while fila:
        atual = fila.pop(0)
        if atual in SINAIS and fila:
            sinal = fila.pop(0)
        elif atual.startswith("--signal="):
            sinal = atual.split("=", 1)[1]
        elif atual[:1] == "-" and len(atual) > 1 and (atual[1:].isdigit() or atual[1:].isupper()):
            sinal = atual[1:]
        elif atual not in ("-e", "--echo", "-w", "-q"):
            resto.append(atual)
    return sinal.removeprefix("SIG"), resto


def main():
    comando = os.path.basename(sys.argv[0])
    sinal, resto = separar(sys.argv[1:])
    if comando == "killall":
        resto = ["-x"] + resto
    achado = subprocess.run([PROCURA[comando], *resto], capture_output=True, text=True)
    if achado.returncode > 1:
        sys.stderr.write(achado.stderr)
        return achado.returncode
    pids = [p for p in achado.stdout.split() if p not in ancestrais() and ler(p, "stat")]
    eu = os.environ.get("CREW_AGENT_NAME", "")
    alheios = [p for p in pids if agente(p) != eu]
    if alheios:
        meus = [p for p in pids if p not in alheios]
        sys.stderr.write("RECUSADO: %d processo(s) desse padrão não são seus; nada foi parado. Os seus: %s. Use kill com o PID.\n" % (len(alheios), " ".join(meus) or "nenhum"))
        return 3
    if not pids:
        return 1
    return subprocess.run(["/bin/kill", "-s", sinal, "--", *pids]).returncode


if __name__ == "__main__":
    sys.exit(main())
