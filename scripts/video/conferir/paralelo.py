import json
import os
import sys
import tempfile
import time
from dataclasses import dataclass

from scripts.video.conferir import paralelo_exec, paralelo_plano
from scripts.video.conferir.base import ErroDeConferencia
from scripts.video.conferir.medicao import RelatorioMedido

PEDACOS_DA_VARREDURA = 1


def argumentos_base(args, cache):
    base = ["conferir", args.video]
    pares = (("--parte", args.parte), ("--raiz", args.raiz), ("--comando-montar", args.comando_montar), ("--prosodia", args.prosodia), ("--soltas", args.soltas), ("--aprovado", args.aprovado), ("--legendas", args.legendas), ("--cache", cache), ("--threads", str(args.threads)))
    for flag, valor in pares:
        if valor:
            base += [flag, valor]
    return base


def argumentos_do_job(job, args, cache):
    base = argumentos_base(args, cache)
    if job.nome == "ouvido":
        base += [a for par in (("--ouvido", args.ouvido), ("--trechos", args.trechos)) if par[1] for a in par]
    if job.nome in ("fundo", "revelacao"):
        base += ["--pedacos", str(getattr(args, "pedacos", None) or PEDACOS_DA_VARREDURA)]
    return base


def ler_itens(processo):
    try:
        with open(processo.saida, encoding="utf-8") as arquivo:
            return json.load(arquivo)["itens"]
    except (OSError, ValueError, KeyError) as erro:
        raise ErroDeConferencia(f"o grupo {'+'.join(processo.job.so)} ({processo.job.nome}) não deixou relatório: {erro}") from erro


def medidas_dos_jobs(feitos):
    todas = []
    for h in feitos.values():
        try:
            with open(h.medidas, encoding="utf-8") as arquivo:
                todas += json.load(arquivo)
        except (OSError, ValueError, AttributeError):
            continue
    return todas


def resumo_dos_tempos(feitos, total, medidas, limite):
    return {"paralelo": limite, "segundos_total": round(total, 1), "pico_total_cgroup_mb": medidas.get("pico_total_mb", 0), "jobs": [h.resumo() for h in feitos.values()]}


def tabela(resumo):
    linhas = [f"paralelo {resumo['paralelo']}: {resumo['segundos_total']} s no total, pico somado {resumo['pico_total_cgroup_mb']} MB"]
    linhas += [f"  {j['job']} ({'+'.join(j['grupos'])}, {j['fase']}): {j['segundos']} s, pico {j['pico_rss_mb']} MB (maior processo), {j['pico_cgroup_mb']} MB (grupo de processos)" for j in resumo["jobs"]]
    return "\n".join(linhas)


@dataclass
class Sessao:
    ordem: tuple
    limite: int
    escrever: object = None
    iniciar_com: object = paralelo_exec.Processo
    dormir: object = time.sleep


def conferir(video, op, args, sessao):
    from scripts.video.conferir import principal

    querem = tuple(g for g in sessao.ordem if g in (op.so or sessao.ordem))
    jobs = paralelo_plano.planejar(querem)
    if len(querem) <= 1 or len(jobs) <= 1:
        return principal.conferir(video, op)
    inicio, medidas = time.monotonic(), {}
    with tempfile.TemporaryDirectory(prefix="conferir-") as pasta:
        cache = op.cache or os.path.join(pasta, "cache")

        def iniciar(job):
            prefixo, app = paralelo_exec.comando_do_job(job, argumentos_do_job(job, args, cache), sys.executable, paralelo_exec.com_systemd())
            return sessao.iniciar_com(job, prefixo, app, pasta)

        feitos = paralelo_exec.executar(jobs, sessao.limite, iniciar, paralelo_exec.Ambiente(dormir=sessao.dormir, medidas=medidas))
        itens = {nome: ler_itens(h) for nome, h in feitos.items()}
        medicoes = medidas_dos_jobs(feitos)
        resumo = resumo_dos_tempos(feitos, time.monotonic() - inicio, medidas, sessao.limite)
    if sessao.escrever is not None:
        sessao.escrever(tabela(resumo), sys.stderr)
    if getattr(args, "tempos", None):
        with open(args.tempos, "w", encoding="utf-8") as arquivo:
            json.dump(resumo, arquivo, ensure_ascii=False, indent=1)
    rel = RelatorioMedido()
    rel.medicoes = medicoes
    rel.itens = paralelo_plano.fundir(jobs, itens, sessao.ordem)
    return rel
