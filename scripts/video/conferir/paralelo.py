import json
import os
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass

from scripts.video.conferir import cortes, janelas, paralelo_exec, paralelo_plano
from scripts.video.conferir.base import ErroDeConferencia
from scripts.video.conferir.contexto import Conferencia
from scripts.video.conferir.medicao import RelatorioMedido

PEDACOS_DA_VARREDURA = 4
TUDO = "tudo"


def argumentos_base(args, cache):
    base = ["conferir", args.video]
    pares = (("--parte", args.parte), ("--raiz", args.raiz), ("--comando-montar", args.comando_montar), ("--prosodia", args.prosodia), ("--soltas", args.soltas), ("--aprovado", args.aprovado), ("--legendas", args.legendas), ("--cache", cache), ("--threads", str(args.threads)), *zip(("--antes", "--antes-saida", "--janelas"), janelas.pedidos(args)))
    for flag, valor in pares:
        if valor:
            base += [flag, valor]
    if getattr(args, "experimentais", False):
        base.append("--experimentais")
    return base


def argumentos_do_job(job, args, cache):
    base = argumentos_base(args, cache)
    if job.nome in ("ouvido", TUDO):
        base += [a for par in (("--ouvido", args.ouvido), ("--trechos", args.trechos)) if par[1] for a in par]
    if job.nome in ("fundo", "revelacao", TUDO):
        base += ["--pedacos", str(getattr(args, "pedacos", None) or PEDACOS_DA_VARREDURA)]
    return base


def ler_itens(processo):
    try:
        with open(processo.saida, encoding="utf-8") as arquivo:
            return json.load(arquivo)["itens"]
    except (OSError, ValueError, KeyError) as erro:
        raise ErroDeConferencia(f"o grupo {paralelo_exec.grupos_de(processo.job)} ({processo.job.nome}) não deixou relatório: {erro}") from erro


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


def unidade_do(job):
    return f"conferir-{job.nome}-{os.getpid()}-{uuid.uuid4().hex[:8]}"


def job_unico(querem, op):
    mem = paralelo_plano.MEMORIA_DO_OUVIDO if not op.so or any(g in paralelo_plano.DO_OUVIDO for g in querem) else paralelo_plano.MEMORIA_PADRAO
    return paralelo_plano.Job(TUDO, tuple(op.so), "", paralelo_exec.limite_sob_o_pai(mem, paralelo_exec.folga_do_pai_mb()))


def rodar_jobs(jobs, sessao, pasta, argumentos):
    def iniciar(job):
        scope = paralelo_exec.prefixo_do_scope(job, paralelo_exec.com_systemd(), unidade_do(job))
        prefixo, app = paralelo_exec.comando_do_job(job, argumentos(job), sys.executable, scope)
        return sessao.iniciar_com(job, prefixo, app, pasta)

    medidas = {}
    feitos = paralelo_exec.executar(jobs, sessao.limite, iniciar, paralelo_exec.Ambiente(dormir=sessao.dormir, medidas=medidas))
    return feitos, medidas


def preparar_plano(op, jobs, cache):
    if not op.parte or op.experimentais:
        return
    if sum(cortes.usa_plano(j.fase, j.so) for j in jobs) < 2:
        return
    parte = Conferencia._parte(op)
    parte.pasta_do_cache = cache
    cortes.plano_da_parte(parte)


def conferir(video, op, args, sessao):
    querem = tuple(g for g in sessao.ordem if g in (op.so or sessao.ordem))
    jobs = paralelo_plano.planejar(querem)
    sozinho = sessao.limite <= 1 or len(querem) <= 1 or len(jobs) <= 1
    jobs = [job_unico(querem, op)] if sozinho else jobs
    inicio = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="conferir-") as pasta:
        cache = op.cache or os.path.join(pasta, "cache")
        preparar_plano(op, jobs, cache)
        feitos, medidas = rodar_jobs(jobs, sessao, pasta, lambda job: argumentos_do_job(job, args, cache))
        itens = {nome: ler_itens(h) for nome, h in feitos.items()}
        medicoes = medidas_dos_jobs(feitos)
        resumo = resumo_dos_tempos(feitos, time.monotonic() - inicio, medidas, sessao.limite)
    if sessao.escrever is not None and not sozinho:
        sessao.escrever(tabela(resumo), sys.stderr)
    if getattr(args, "tempos", None):
        with open(args.tempos, "w", encoding="utf-8") as arquivo:
            json.dump(resumo, arquivo, ensure_ascii=False, indent=1)
    rel = RelatorioMedido()
    rel.medicoes = medicoes
    rel.itens = paralelo_plano.fundir(jobs, itens, sessao.ordem)
    return rel
