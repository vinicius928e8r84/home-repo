import contextlib
import json
import os
import re
import resource
import time

ETAPAS = ("montar", "conferir", "revisar", "entregar")
ARQUIVO = os.environ.get("VIDEO_LOG_ETAPAS") or os.path.expanduser("~/video-dados/log/etapas.jsonl")
extras = {}


def anotar(**campos):
    extras.update(campos)


def uso():
    eu, filhos = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    return eu.ru_utime + eu.ru_stime + filhos.ru_utime + filhos.ru_stime, max(eu.ru_maxrss, filhos.ru_maxrss) / 1024


def quem_e(argv):
    texto = " ".join(argv)
    parte = re.search(r"(?:^|[/\s])(parte-\d+)", texto)
    versao = re.search(r"(parte-\d+-v[\w.]*?)(?:\.(?:mp4|json|md))?(?=\s|$)", texto) or re.search(r"([^/\s]+)\.mp4", texto)
    return (parte.group(1) if parte else None), (versao.group(1) if versao else None)


def gravar(linha, arquivo=None):
    arquivo = arquivo or ARQUIVO
    try:
        os.makedirs(os.path.dirname(arquivo), exist_ok=True)
        with open(arquivo, "a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    except Exception:
        return


@contextlib.contextmanager
def medindo(argv):
    if not argv or argv[0] not in ETAPAS:
        yield
        return
    extras.clear()
    cpu0, inicio = uso()[0], time.time()
    try:
        yield
    finally:
        registrar(argv, inicio, cpu0)


def registrar(argv, inicio, cpu0):
    try:
        cpu, pico = uso()
        parte, versao = quem_e(argv[1:])
        gravar(dict(etapa=argv[0], parte=parte, versao=versao, inicio=time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(inicio)),
                    relogio_s=round(time.time() - inicio, 1), cpu_s=round(cpu - cpu0, 1), pico_filho_mb=round(pico),
                    refeitos=extras.get("refeitos"), argumentos=argv[1:]))
    except Exception:
        return
