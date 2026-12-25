import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import NamedTuple

from scripts.video.conferir.base import ErroDeConferencia, Relatorio

ARQUIVO = Path(__file__).with_name("orcamentos.json")
INTERVALO_S = 0.05
SAIDA_ESTOUROU = 3
VARIAVEL = "CONFERIR_EM_CURSO"
MORTE_POR_MEMORIA = (137, -9)
FORA = "fora das checagens"
SOBRA_MINIMA_S = 0.05


class RelatorioMedido(Relatorio):
    def __init__(self):
        super().__init__()
        self.medicoes = []


def carregar(caminho=None):
    caminho = caminho or ARQUIVO
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    padrao = dados["padrao"]
    sem_motivo = [n for n, o in dados["checagens"].items() if (o.get("cpu_s", 0) > padrao["cpu_s"] or o.get("pico_mb", 0) > padrao["pico_mb"]) and not o.get("motivo", "").strip()]
    if sem_motivo:
        raise ErroDeConferencia(f"{caminho}: orçamento acima do padrão sem motivo escrito em {', '.join(sem_motivo)}")
    return dados


def rss_mb(pid):
    try:
        linhas = Path(f"/proc/{pid}/status").read_text(encoding="utf-8").splitlines()
        return next((int(linha.split()[1]) / 1024 for linha in linhas if linha.startswith("VmRSS:")), 0.0)
    except (OSError, ValueError):
        return 0.0


def filhos(pid):
    achados = []
    try:
        for tarefa in os.listdir(f"/proc/{pid}/task"):
            achados += [int(p) for p in Path(f"/proc/{pid}/task/{tarefa}/children").read_text().split()]
    except (OSError, ValueError):
        pass
    return achados


def arvore_mb(pid):
    return rss_mb(pid) + sum(arvore_mb(f) for f in filhos(pid))


def cpu_s():
    t = os.times()
    return t.user + t.system + t.children_user + t.children_system


class Pico:
    def __init__(self, ler=lambda: arvore_mb(os.getpid())):
        self.ler, self.mb, self.base = ler, 0.0, 0.0
        self.parar = threading.Event()
        self.fio = threading.Thread(target=self.rodar, daemon=True)

    def rodar(self):
        while not self.parar.wait(INTERVALO_S):
            self.mb = max(self.mb, self.ler())

    def delta(self):
        return max(0.0, max(self.mb, self.ler()) - self.base)

    def __enter__(self):
        self.base = self.mb = self.ler()
        self.fio.start()
        return self

    def __exit__(self, *_):
        self.parar.set()
        self.fio.join()
        self.mb = max(self.mb, self.ler())


def nome_de(fn):
    modulo = getattr(fn, "__module__", "") or ""
    return f"{modulo.rsplit('.', 1)[-1]}.{getattr(fn, '__name__', 'etapa')}"


def marcar(nome):
    destino = os.environ.get(VARIAVEL)
    if destino:
        Path(destino).write_text(nome, encoding="utf-8")


def em_curso_de(caminho):
    try:
        return Path(caminho).read_text(encoding="utf-8").strip()
    except (OSError, TypeError):
        return ""


def sem_memoria(grupos, codigo, caminho, limite):
    onde = em_curso_de(caminho)
    return f"sem memória (out of memory) em {onde or 'um passo fora das checagens medidas'}: o grupo {grupos} foi morto com código {codigo} ao passar de {limite}"


def etapa(c, nome, fazer):
    medicoes = getattr(getattr(c, "rel", None), "medicoes", None)
    if medicoes is None:
        return fazer()
    marcar(nome)
    inicio, cpu = time.monotonic(), cpu_s()
    with Pico() as pico:
        try:
            return fazer()
        except MemoryError as erro:
            raise ErroDeConferencia(f"sem memória em {nome}") from erro
        finally:
            marcar("")
            medicoes.append({"check": nome, "segundos": round(time.monotonic() - inicio, 1), "cpu_s": round(cpu_s() - cpu, 1), "pico_mb": round(pico.delta()), **do_video(c, nome)})


def do_video(c, nome):
    if "cpu_por_s" not in carregar()["checagens"].get(nome, {}):
        return {}
    try:
        return {"video_s": round(c.duracao(), 1)}
    except (AttributeError, KeyError, ValueError, ErroDeConferencia):
        return {}


def checar(c, fn, *args):
    return etapa(c, nome_de(fn), lambda: fn(*args))


def limite_de(orcamentos, nome, video_s=0.0):
    lim = {**orcamentos["padrao"], **orcamentos["checagens"].get(nome.split(" (")[0], {})}
    return {**lim, "cpu_s": max(lim["cpu_s"], round(lim.get("cpu_por_s", 0) * video_s))}


def estouros(medicoes, orcamentos):
    achados = []
    for m in medicoes:
        lim = limite_de(orcamentos, m["check"], m.get("video_s", 0.0))
        if m["cpu_s"] > lim["cpu_s"]:
            achados.append(f"{m['check']}: {m['cpu_s']} s de CPU, orçamento de {lim['cpu_s']} s")
        if m["pico_mb"] > lim["pico_mb"]:
            achados.append(f"{m['check']}: pico de {m['pico_mb']} MB, orçamento de {lim['pico_mb']} MB")
    total = sum(m["cpu_s"] for m in medicoes)
    if total > orcamentos["total"]["cpu_s"]:
        achados.append(f"total da conferência: {total:.0f} s de CPU, orçamento de {orcamentos['total']['cpu_s']} s")
    return achados


def tabela(medicoes, orcamentos):
    linhas = [f"{'checagem':46} {'relógio s':>9} {'CPU s':>7} {'pico MB':>8}  orçamento"]
    for m in sorted(medicoes, key=lambda m: -m["cpu_s"]):
        lim = limite_de(orcamentos, m["check"], m.get("video_s", 0.0))
        linhas.append(f"{m['check']:46} {m['segundos']:9.1f} {m['cpu_s']:7.1f} {m['pico_mb']:8d}  {lim['cpu_s']} s / {lim['pico_mb']} MB")
    cpu, relogio = sum(m["cpu_s"] for m in medicoes), sum(m["segundos"] for m in medicoes)
    linhas.append(f"total: {relogio:.1f} s de relógio, {cpu:.1f} s de CPU, orçamento da conferência {orcamentos['total']['cpu_s']} s de CPU")
    return "\n".join(linhas)


def sobra_do_processo(medicoes, quem, desde):
    sobra = cpu_s() - desde - sum(m["cpu_s"] for m in medicoes)
    return [{"check": f"{FORA} ({quem or 'processo principal'})", "segundos": 0.0, "cpu_s": round(sobra, 1), "pico_mb": 0}] if sobra >= SOBRA_MINIMA_S else []


class Processo(NamedTuple):
    filho: bool = False
    quem: str = ""
    desde: float = 0.0


def encerrar(rel, escrever, destino=None, processo=None):
    processo = processo or Processo()
    medicoes = getattr(rel, "medicoes", None)
    if not medicoes:
        return 0
    medicoes = [*medicoes, *sobra_do_processo(medicoes, processo.quem, processo.desde)]
    if destino:
        Path(destino).write_text(json.dumps(medicoes, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if processo.filho:
        return 0
    orcamentos = carregar()
    escrever(tabela(medicoes, orcamentos), sys.stderr)
    achados = estouros(medicoes, orcamentos)
    for a in achados:
        escrever(f"ORÇAMENTO ESTOURADO — {a}. Conserte a checagem ou escreva o motivo em scripts/video/conferir/orcamentos.json", sys.stderr)
    return SAIDA_ESTOUROU if achados else 0
