import functools
import json
import re
import sys
from pathlib import Path

from scripts.video.conferir import cache
from scripts.video.conferir.base import SEM, ErroDeConferencia

MARGEM_S = 1.0
TEMPO = re.compile(r"(\d+):(\d\d(?:\.\d+)?)")


def segundos_de(texto):
    achado = TEMPO.search(texto)
    return int(achado.group(1)) * 60 + float(achado.group(2)) if achado else None


class Janelas:

    def __init__(self, mudadas, antes):
        self.mudadas, self.antes, self.margem, self.medidos = mudadas, antes, MARGEM_S, []

    def toca(self, t0, t1):
        return any(t0 < b + self.margem and t1 > a - self.margem for a, b in self.mudadas)

    def fora(self, t):
        return not self.toca(t, t) and not any(a <= t <= b for a, b in self.medidos)

    def do_check(self, quem, selo):
        itens = [i for i in self.antes if i.get("check") == quem]
        sem_prova = any(i.get("selo") != selo or i["estado"] == SEM or any(segundos_de(d) is None for d in i["detalhes"]) for i in itens)
        return None if not itens or sem_prova else itens


def mede(c, t0, t1):
    j = getattr(c, "janelas", None)
    dentro = j is None or j.toca(t0, t1)
    if j is not None and dentro:
        j.medidos.append((t0, t1))
    return dentro


def faixas(c, intervalos=None):
    j = getattr(c, "janelas", None)
    if j is None:
        return None
    pedidos = intervalos if intervalos is not None else [(a - j.margem, b + j.margem) for a, b in j.mudadas]
    juntas = []
    for de, ate in sorted((max(0.0, a), b) for a, b in pedidos):
        if juntas and de <= juntas[-1][1]:
            juntas[-1][1] = max(juntas[-1][1], ate)
        else:
            juntas.append([de, ate])
    return [tuple(f) for f in juntas]


def ler_janelas(caminho):
    try:
        return [(float(j["t0"]), float(j["t1"])) for j in json.loads(Path(caminho).read_text(encoding="utf-8"))]
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise ErroDeConferencia(f"não consegui ler as janelas {caminho}: {erro}") from erro


def ler_anterior(caminho):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        raise ErroDeConferencia(f"não consegui ler o relatório anterior {caminho}: {erro}") from erro


def abrir(op):
    if not getattr(op, "antes", None):
        return None
    return Janelas(ler_janelas(op.janelas), ler_anterior(op.antes_saida).get("itens", []))


def pedidos(args):
    return tuple(getattr(args, n, None) for n in ("antes", "antes_saida", "janelas"))


def erro_do_pedido(args):
    pedidos_do_re_check = pedidos(args)
    if not any(pedidos_do_re_check):
        return None
    if not all(pedidos_do_re_check):
        return "--antes, --antes-saida e --janelas andam juntos: o vídeo anterior, o --saida JSON da conferência completa dele e as janelas que mudaram"
    if ler_anterior(args.antes_saida).get("sha") != cache.resumo_dos_bytes(args.antes):
        return f"{args.antes_saida} não é a conferência de {args.antes}: os bytes do vídeo anterior não batem com o selo do relatório"
    return None


@functools.lru_cache(maxsize=None)
def selo_de(modulo):
    return cache.assinatura_do_codigo(modulo)


def mesclar(itens, desde, velhos, j):
    for v in velhos:
        ficam = [d for d in v["detalhes"] if j.fora(segundos_de(d))]
        novo = next((i for i in itens[desde:] if (i["grupo"], i["nome"]) == (v["grupo"], v["nome"])), None)
        if ficam and novo is None:
            novo = {**v, "detalhes": []}
            itens.append(novo)
        if ficam:
            novo["detalhes"] = [*novo["detalhes"], *ficam]
            novo["estado"] = v["estado"]
            novo["texto"] = re.sub(r"^\d+", str(len(novo["detalhes"])), v["texto"])


def reusar(fn, margem=MARGEM_S):
    modulo = sys.modules[fn.__module__]
    quem = f"{fn.__module__.rsplit('.', 1)[-1]}.{fn.__name__}"

    @functools.wraps(fn)
    def com_janelas(c, *args):
        selo, j = selo_de(modulo), getattr(c, "janelas", None)
        velhos = j.do_check(quem, selo) if j else None
        desde = len(c.rel.itens)
        if velhos is None:
            c.janelas = None
        else:
            j.margem, j.medidos = margem, []
        try:
            fn(c, *args)
        finally:
            c.janelas = j
        if velhos is not None:
            mesclar(c.rel.itens, desde, velhos, j)
        for i in c.rel.itens[desde:]:
            i["check"], i["selo"] = quem, selo

    return com_janelas
