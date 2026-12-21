import os
import threading
import time
from contextlib import contextmanager

_aqui = threading.local()
_total, _trava = {}, threading.Lock()
ORDEM = ["ler fonte", "cursor", "mascara", "resize", "pintor", "mapa pronto", "compor", "codificar", "resto"]


def abrir():
    _aqui.f = {}
    _aqui.inicio = time.thread_time()


@contextmanager
def fase(nome):
    f = getattr(_aqui, "f", None)
    if f is None:
        yield
        return
    t = time.thread_time()
    try:
        yield
    finally:
        f[nome] = f.get(nome, 0.0) + time.thread_time() - t


def cpu_do_processo(pid):
    if not isinstance(pid, int):
        return 0.0
    try:
        campos = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
        return (int(campos[11]) + int(campos[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError):
        return 0.0


def somar(nome, segundos):
    f = getattr(_aqui, "f", None)
    if f is not None:
        f[nome] = f.get(nome, 0.0) + segundos
        f["_fora"] = f.get("_fora", 0.0) + segundos


def fechar(quadros):
    f, inicio = getattr(_aqui, "f", None), getattr(_aqui, "inicio", None)
    _aqui.f = None
    if f is None:
        return
    f["resto"] = max(0.0, time.thread_time() - inicio - (sum(f.values()) - 2 * f.pop("_fora", 0.0)))
    with _trava:
        for k, v in f.items():
            _total[k] = _total.get(k, 0.0) + v
        _total["quadros"] = _total.get("quadros", 0) + quadros


def tabela():
    n = _total.get("quadros", 0)
    if not n:
        return ""
    soma = sum(_total.get(k, 0.0) for k in ORDEM)
    linhas = [f"CPU por fase do clipe de mapa ({n} quadros, {soma:.1f} CPU-s, {soma / n:.3f} CPU-s por quadro):"]
    linhas += [f"  {k:12s} {_total.get(k, 0.0):8.1f} s  {_total.get(k, 0.0) / n:.4f} s/quadro  {_total.get(k, 0.0) / soma * 100:4.1f}%" for k in ORDEM]
    return "\n".join(linhas)


def zerar():
    with _trava:
        _total.clear()
