import contextlib
import json
import os
import re
import resource
import time

ETAPAS = ("montar", "juntar", "conferir", "revisar", "entregar")
HORA = "%Y-%m-%dT%H:%M:%S%z"
ARQUIVO = os.environ.get("VIDEO_LOG_ETAPAS") or "/home/factory/video-dados/log/etapas.jsonl"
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


def nome_da(argv):
    return "preparar" if argv[0] == "montar" and "preparar" in argv else argv[0]


def saiu(codigo):
    extras["saida"] = codigo
    return codigo


def hora(t):
    return time.strftime(HORA, time.localtime(t))


def falha(erro):
    if isinstance(erro, SystemExit):
        return f"saida {erro.code}" if erro.code else None
    if erro is not None:
        return type(erro).__name__
    return f"saida {extras['saida']}" if extras.get("saida") else None


def pico_do_pedido():
    try:
        with open("/proc/self/cgroup", encoding="utf-8") as f:
            grupo = f.read().strip().rpartition("::")[2]
        if not re.search(r"/run-[^/]+\.scope$", grupo):
            return None
        with open(f"/sys/fs/cgroup{grupo}/memory.peak", encoding="utf-8") as f:
            return round(int(f.read()) / 1048576)
    except (OSError, ValueError):
        return None


def do_dono(argv, fim):
    if argv[0] == "entregar" and extras.get("saida") == 0:
        return {"liberado_ao_dono": hora(fim)}
    if argv[0] == "revisar" and "--notas" in argv[:-1]:
        return {"notas_do_dono": hora(os.path.getmtime(argv[argv.index("--notas") + 1]))}
    return {}


def do_pedido():
    espera = os.environ.get("CREW_PESADO_ESPERA_S")
    return {"pedido": os.environ.get("CREW_PESADO_ID"), "espera_s": int(espera), "pico_pedido_mb": pico_do_pedido()} if espera else {}


def dos_clipes():
    if "clipes" not in extras:
        return {}
    return {"clipes_refeitos": extras["clipes_refeitos"], "clipes_reusados": extras["clipes"] - extras["clipes_refeitos"]}


def tentar(medir, *args):
    try:
        return medir(*args)
    except Exception:
        return {}


@contextlib.contextmanager
def medindo(argv):
    if not argv or argv[0] not in ETAPAS:
        yield saiu
        return
    extras.clear()
    cpu0, inicio, erro = uso()[0], time.time(), None
    try:
        yield saiu
    except BaseException as e:
        erro = e
        raise
    finally:
        registrar(argv, inicio, cpu0, erro)


def registrar(argv, inicio, cpu0, erro=None):
    try:
        fim = time.time()
        cpu, pico = uso()
        parte, versao = (None, extras["versao"]) if "versao" in extras else quem_e(argv[1:])
        gravar(dict(etapa=nome_da(argv), parte=parte, versao=versao, inicio=hora(inicio), fim=hora(fim),
                    relogio_s=round(fim - inicio, 1), cpu_s=round(cpu - cpu0, 1), pico_filho_mb=round(pico),
                    refeitos=extras.get("refeitos"), falha=falha(erro), argumentos=argv[1:],
                    **tentar(dos_clipes), **tentar(do_pedido), **tentar(do_dono, argv, fim)))
    except Exception:
        return
