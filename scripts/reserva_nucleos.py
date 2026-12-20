import os

ETAPAS_DE_RENDER = ("video", "final", "tudo", "amostra")


def nucleos_do_render(total=None):
    total = total or os.cpu_count() or 1
    return set(range(total * 3 // 4)) if total >= 4 else set()


def fixar_render(etapa, total=None):
    nucleos = nucleos_do_render(total)
    if etapa not in ETAPAS_DE_RENDER or not nucleos or not hasattr(os, "sched_setaffinity"):
        return False
    os.sched_setaffinity(0, nucleos)
    return True


def e_render(argumentos):
    return "scripts.video" in argumentos and "montar" in argumentos and any(e in argumentos for e in ETAPAS_DE_RENDER)


def render_ativo(raiz="/proc"):
    try:
        pids = [p for p in os.listdir(raiz) if p.isdigit() and int(p) != os.getpid()]
    except OSError:
        return False
    for pid in pids:
        try:
            with open(os.path.join(raiz, pid, "cmdline"), "rb") as f:
                argumentos = f.read().decode(errors="replace").split("\0")
        except OSError:
            continue
        if e_render(argumentos):
            return True
    return False


def prefixo_dos_outros(total=None):
    total = total or os.cpu_count() or 1
    nucleos = nucleos_do_render(total)
    if not nucleos or not render_ativo():
        return ""
    return "taskset -c %d-%d " % (len(nucleos), total - 1)
