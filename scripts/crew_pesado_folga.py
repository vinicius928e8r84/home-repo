import os
import time

CGROUP = "/sys/fs/cgroup"
VAGAS = 2
MEMORIA_LIVRE = 10 * 2 ** 30
USO_MAXIMO = 0.75
NUCLEOS_MINIMOS = 8
MARCA = "CREW_PESADO_EXTRA"


def campo(arquivo, nome):
    with open(os.path.join(CGROUP, arquivo), encoding="utf-8") as f:
        return next(int(linha.split()[1]) for linha in f if linha.split()[0] == nome)


def limite_de_memoria():
    with open(os.path.join(CGROUP, "memory.max"), encoding="utf-8") as f:
        return int(f.read())


def todos_os_nucleos():
    return sorted(os.sched_getaffinity(1))


def nucleos_extras():
    todos = todos_os_nucleos()
    return todos[-(len(todos) // 4):]


class Medidor:
    def __init__(self):
        self.antes = None

    def cabe(self):
        try:
            livre = limite_de_memoria() - campo("memory.stat", "anon")
            agora, total = (time.time(), campo("cpu.stat", "usage_usec") / 1e6), len(todos_os_nucleos())
        except (OSError, ValueError, StopIteration, AttributeError):
            return False
        antes, self.antes = self.antes, agora
        if antes is None or agora[0] <= antes[0] or total < NUCLEOS_MINIMOS:
            return False
        usados = (agora[1] - antes[1]) / (agora[0] - antes[0])
        return livre >= MEMORIA_LIVRE and usados < USO_MAXIMO * total


def nos_extras(comando):
    return ["taskset", "-c", ",".join(map(str, nucleos_extras())), *comando]
