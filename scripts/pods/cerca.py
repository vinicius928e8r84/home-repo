import contextlib
import json
import os
import sys

NICE = 10
VAGA_EXTRA = "CREW_PESADO_EXTRA=1"


def ler(pid, nome):
    try:
        with open("/proc/%s/%s" % (pid, nome), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def arvore(raizes):
    filhos, todos, fila = {}, set(), list(raizes)
    for pid in filter(str.isdigit, os.listdir("/proc")):
        resto = ler(pid, "stat").rpartition(")")[2].split()
        if resto:
            filhos.setdefault(resto[1], []).append(pid)
    while fila:
        pid = fila.pop()
        if pid not in todos and VAGA_EXTRA not in ler(pid, "environ").split("\0"):
            todos.add(pid)
            fila += filhos.get(pid, [])
    return todos


def raizes(nomes):
    marcas = {"CREW_AGENT_NAME=" + nome for nome in nomes}
    achadas = {pid for pid in filter(str.isdigit, os.listdir("/proc")) if marcas & set(ler(pid, "environ").split("\0"))}
    for nome in nomes:
        with contextlib.suppress(OSError, ValueError, KeyError), open(os.path.expanduser("~/crew-state/%s/state.json" % nome)) as f:
            achadas.add(str(json.load(f)["pid"]))
    return achadas


def linhas(pids):
    for pid in pids:
        with contextlib.suppress(OSError):
            yield from map(int, os.listdir("/proc/%s/task" % pid))


def prender(linha, metade):
    with contextlib.suppress(OSError):
        if os.sched_getaffinity(linha) - metade:
            os.sched_setaffinity(linha, metade)
            os.setpriority(os.PRIO_PROCESS, linha, max(NICE, os.getpriority(os.PRIO_PROCESS, linha)))
            return 1
    return 0


def cercar(nomes):
    todos = sorted(os.sched_getaffinity(1))
    metade = set(todos[:max(1, len(todos) // 2)])
    return sum(prender(linha, metade) for linha in linhas(arvore(raizes(nomes))))


if __name__ == "__main__":
    print(cercar(sys.argv[1:]))
