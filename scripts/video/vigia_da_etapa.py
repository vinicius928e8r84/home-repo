import json
import os
import select
import signal
import sys
import time

INTERVALO_S = 1.0
VIVA, ACABOU, MORREU = range(3)


def ler(pid, nome):
    with open(f"/proc/{pid}/{nome}", encoding="utf-8", errors="replace") as f:
        return f.read()


def familia(pid):
    try:
        diretos = [int(p) for tarefa in os.listdir(f"/proc/{pid}/task") for p in ler(pid, f"task/{tarefa}/children").split()]
    except (OSError, ValueError):
        return [pid]
    return [pid, *(q for filho in diretos if filho != os.getpid() for q in familia(filho))]


def memoria_kb(pid):
    for nome, campo in (("smaps_rollup", "Pss:"), ("status", "VmRSS:")):
        try:
            return next(int(linha.split()[1]) for linha in ler(pid, nome).splitlines() if linha.startswith(campo))
        except (OSError, ValueError, StopIteration):
            continue
    return 0


def cpu_s(pid):
    try:
        return sum(int(x) for x in ler(pid, "stat").rpartition(")")[2].split()[11:15]) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError):
        return 0.0


def olhar(pai):
    todos = familia(pai)
    return sum(map(memoria_kb, todos)) / 1024, sum(map(cpu_s, todos))


def sinal_da_etapa(pai):
    if select.select([0], [], [], INTERVALO_S)[0]:
        return ACABOU if os.read(0, 1) else MORREU
    return VIVA if os.getppid() == pai else MORREU


def main(destino, linha, inicio):
    for sinal in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sinal, signal.SIG_IGN)
    pai, comeco, linha = os.getppid(), float(inicio), json.loads(linha)
    pico, cpu0 = olhar(pai)
    cpu = cpu0
    while (estado := sinal_da_etapa(pai)) == VIVA:
        agora, gasto = olhar(pai)
        pico, cpu = max(pico, agora), max(cpu, gasto)
    if estado == ACABOU:
        os.write(1, str(round(pico)).encode())
        return
    fim = time.time()
    linha.update(fim=time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(fim)), relogio_s=round(fim - comeco, 1), cpu_s=round(cpu - cpu0, 1), pico_total_mb=round(pico), falha="morta sem avisar")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
