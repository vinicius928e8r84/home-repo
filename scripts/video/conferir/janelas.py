import functools
import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from scripts.video import mudou
from scripts.video.conferir import cache
from scripts.video.conferir.base import LIMITES, SEM, ErroDeConferencia, mmss

MARGEM_S = 1.0
TEMPO = re.compile(r"(\d+):(\d\d(?:\.\d+)?)")


def tempos_de(texto):
    return [int(m) * 60 + float(s) for m, s in TEMPO.findall(texto)]


def segundos_de(texto):
    achados = tempos_de(texto)
    return achados[0] if achados else None


def trecho_de(texto):
    achados = tempos_de(texto)
    return (min(achados), max(achados)) if achados else None


class Janelas:

    def __init__(self, mudadas, antes):
        self.mudadas, self.antes, self.margem, self.medidos = mudadas, antes, MARGEM_S, []

    def toca(self, t0, t1):
        return any(t0 < b + self.margem and t1 > a - self.margem for a, b in self.mudadas)

    def fora(self, t0, t1):
        return not self.toca(t0, t1) and not any(t0 <= b and a <= t1 for a, b in self.medidos)

    def alargar(self, trechos):
        mudou = True
        while mudou:
            mudou = False
            for t0, t1 in trechos:
                if self.toca(t0, t1) and not any(a <= t0 and t1 <= b for a, b in self.mudadas):
                    self.mudadas.append((t0, t1))
                    mudou = True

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


def pacotes(video):
    campos = "stream=time_base:packet=pts,duration,flags,data_hash"
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", campos, "-show_data_hash", "sha256", "-of", "json", str(video)]
    try:
        dados = json.loads(subprocess.check_output(cmd))
        base = Fraction(dados["streams"][0]["time_base"])
        return sorted((p["pts"] * base, "K" in p["flags"], p["data_hash"], p["duration"] * base) for p in dados["packets"])
    except (subprocess.CalledProcessError, ValueError, KeyError, IndexError, TypeError):
        return None


def grupos(lista):
    inicio = fim = 0
    quadros, saida = [], []
    for t, chave, h, duracao in lista:
        if t != fim or duracao <= 0:
            return []
        if chave:
            if quadros:
                saida.append((inicio, t, tuple(quadros)))
            inicio, quadros = t, []
        elif not quadros:
            return []
        quadros.append((h, duracao))
        fim = t + duracao
    if quadros:
        saida.append((inicio, fim, tuple(quadros)))
    return saida


def mudadas_pelos_bytes(antes, novo):
    velhos, atuais = grupos(pacotes(antes) or []), grupos(pacotes(novo) or [])
    try:
        if not velhos or not atuais or mudou.exibicao(antes) != mudou.exibicao(novo):
            return None
    except (subprocess.CalledProcessError, ValueError, KeyError):
        return None
    taxas = [LIMITES[n]["taxa"] for n in ("recorte", "fim_de_take")]
    iguais, mudadas = [], []
    for a, b, delta in mudou.blocos_de_video(velhos, atuais):
        if delta is None or any(delta * taxa % 1 for taxa in taxas):
            mudadas.append((float(a), float(b)))
        else:
            if delta or a:
                mudadas.append((float(a), float(a)))
            iguais.append((float(a + delta), float(b + delta), float(delta)))
    origens = sorted(iguais)
    if not iguais or any(b > c for (_, b, _), (c, _, _) in zip(origens, origens[1:])):
        return None
    if iguais[-1][1] != float(velhos[-1][1]):
        fim = float(atuais[-1][1])
        mudadas.append((fim, fim))
    return mudadas, iguais


def transpor(detalhe, iguais):
    trecho = trecho_de(detalhe)
    if not trecho:
        return None
    de, ate = trecho
    deltas = [d for a, b, d in iguais if a <= de and ate <= b]
    if len(deltas) != 1:
        return None
    if not deltas[0]:
        return detalhe
    if detalhe.startswith("trecho "):
        return None
    return TEMPO.sub(lambda m: mmss(round(segundos_de(m[0]) - deltas[0], 2)), detalhe)


def abrir(op, video):
    if not getattr(op, "antes", None):
        return None
    dadas = ler_janelas(op.janelas)
    resultado = mudadas_pelos_bytes(op.antes, video)
    if resultado is None:
        return None
    mudadas, iguais = resultado
    itens, sem_prova = [], set()
    for item in ler_anterior(op.antes_saida).get("itens", []):
        if not item.get("check"):
            continue
        detalhes = [transpor(d, iguais) for d in item["detalhes"]]
        if None in detalhes:
            sem_prova.add(item["check"])
        else:
            itens.append({**item, "detalhes": detalhes})
    return Janelas(dadas + mudadas, [i for i in itens if i["check"] not in sem_prova])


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


@functools.cache
def selo_de(modulo):
    return cache.assinatura_do_codigo(modulo)


def mesclar(itens, desde, velhos, j):
    for v in velhos:
        ficam = [d for d in v["detalhes"] if j.fora(*trecho_de(d))]
        novo = next((i for i in itens[desde:] if (i["grupo"], i["nome"]) == (v["grupo"], v["nome"])), None)
        if ficam and novo is None:
            novo = {**v, "detalhes": []}
            itens.append(novo)
        if ficam:
            novo["detalhes"] = sorted([*novo["detalhes"], *ficam], key=segundos_de)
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
            j.alargar([trecho_de(d) for v in velhos for d in v["detalhes"]])
        try:
            fn(c, *args)
        finally:
            c.janelas = j
        if velhos is not None:
            mesclar(c.rel.itens, desde, velhos, j)
        for i in c.rel.itens[desde:]:
            i["check"], i["selo"] = quem, selo

    return com_janelas
