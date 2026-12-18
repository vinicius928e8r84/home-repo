from __future__ import annotations

import difflib
import gc
import json
import os
import queue
import re
import threading
import time
from pathlib import Path

from scripts.video import audio, transcricao
from scripts.video.prototipo_treino3.ligado import forma

CERTEZA_MINIMA = 0.5
TROCA_MAXIMA = 3
PARTE = re.compile(r"([\w-]+):(\d+)-(\d+)")
NUMEROS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six",
    "7": "seven", "8": "eight", "9": "nine", "10": "ten", "11": "eleven", "12": "twelve", "ok": "okay",
}


REDUCOES = {
    "wanna": ("want", "to"), "gonna": ("going", "to"), "gotta": ("got", "to"), "lemme": ("let", "me"),
    "kinda": ("kind", "of"), "sorta": ("sort", "of"), "gimme": ("give", "me"), "dunno": ("don't", "know"),
    "outta": ("out", "of"), "lotta": ("lot", "of"), "cause": ("because",), "'cause": ("because",), "cuz": ("because",),
}


class PedidoInvalido(ValueError):
    pass


def frases_por_id(dados: dict) -> dict[str, list[str]]:
    return {
        f["id"]: [i["t"] for i in f["itens"] if "t" in i]
        for c in dados["cenas"] for p in c["pontos"] for f in p["frases"]
    }


def esperadas(frases: dict[str, list[str]], partes: str) -> list[dict]:
    saida = []
    for parte in partes.split(","):
        achado = PARTE.fullmatch(parte)
        if not achado or achado.group(1) not in frases:
            raise PedidoInvalido(f"unknown part: {parte!r}")
        palavras, de, ate = frases[achado.group(1)], int(achado.group(2)), int(achado.group(3))
        if not 0 <= de < ate <= len(palavras):
            raise PedidoInvalido(f"part outside the sentence: {parte!r}")
        saida.extend({"frase": achado.group(1), "i": i, "t": palavras[i]} for i in range(de, ate))
    return saida


def limpa(palavra: str) -> str:
    return palavra.strip(" .,?!:;\"“”")


def chaves(palavra: str) -> tuple[str, ...]:
    dita = forma(palavra)
    dita = NUMEROS.get(dita, dita)
    return REDUCOES.get(dita, (dita,))


def em_pedacos(palavras: list[str]) -> list[tuple[str, int]]:
    return [(pedaco.replace("'", ""), n) for n, palavra in enumerate(palavras) for pedaco in chaves(palavra)]


def _classificar(tipo: str, esperado: int, visto: int, mesma: bool) -> str | None:
    if tipo == "equal" or (tipo == "replace" and mesma):
        return "clara"
    if tipo == "replace" and (esperado == visto or max(esperado, visto) <= TROCA_MAXIMA):
        return "trocada"
    return None


def alinhar(a: list[tuple[str, int]], b: list[tuple[str, int]]) -> tuple[list[dict], list[int]]:
    saida = [{"estado": "faltou", "ouvidas": []} for _ in a]
    a_mais: list[int] = []
    for tipo, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [x[0] for x in a], [x[0] for x in b], autojunk=False).get_opcodes():
        vistas = [x[1] for x in b[j1:j2]]
        mesma = "".join(x[0] for x in a[i1:i2]) == "".join(x[0] for x in b[j1:j2])
        estado = _classificar(tipo, i2 - i1, j2 - j1, mesma)
        if estado is None:
            if tipo in ("replace", "insert"):
                a_mais.extend(vistas)
            continue
        par = tipo == "equal" or (tipo == "replace" and not mesma and i2 - i1 == j2 - j1)
        for k in range(i1, i2):
            saida[k] = {"estado": estado, "ouvidas": [vistas[k - i1]] if par else vistas}
    return saida, a_mais


def julgar(pedida: dict, pedacos: list[dict], ouvidas: list[dict]) -> dict:
    vistas = sorted({j for p in pedacos for j in p["ouvidas"]})
    if not vistas:
        return {**pedida, "estado": "faltou"}
    if all(p["estado"] == "clara" for p in pedacos):
        certeza = min(ouvidas[j]["certeza"] for j in vistas)
        return {**pedida, "estado": "clara" if certeza >= CERTEZA_MINIMA else "fraca", "certeza": certeza}
    return {**pedida, "estado": "trocada", "dito": " ".join(limpa(ouvidas[j]["palavra"]) for j in vistas)}


def comparar(pedidas: list[dict], ditas: list[dict]) -> dict:
    ouvidas = [d for d in ditas if forma(d["palavra"])]
    a, b = em_pedacos([p["t"] for p in pedidas]), em_pedacos([d["palavra"] for d in ouvidas])
    alinhadas, a_mais = alinhar(a, b)
    saida = [julgar(p, [x for x, (_, dono) in zip(alinhadas, a) if dono == n], ouvidas) for n, p in enumerate(pedidas)]
    conta = {estado: sum(1 for p in saida if p["estado"] == estado) for estado in ("clara", "fraca", "trocada", "faltou")}
    return {
        "palavras": saida, "a_mais": [limpa(ouvidas[j]["palavra"]) for j in sorted(set(a_mais))],
        "ouvido": " ".join(limpa(d["palavra"]) for d in ouvidas), "conta": {"total": len(saida), **conta},
    }


def ouvir(motor, pedido: dict) -> dict:
    inicio = time.time()
    with audio.pasta_de_trabalho() as pasta:
        wav = audio.extrair(str(pedido["gravacao"]), os.path.join(pasta, "voz.wav"), 0)
        ditas = transcricao.transcrever(motor, wav)
    return {**comparar(pedido["esperadas"], ditas), "segundos": round(time.time() - inicio, 1)}

OCIOSO_S = 120


class Fila:
    def __init__(self, registro: Path, carregar=transcricao.carregar_modelo, ouvir_uma=ouvir):
        self.registro, self.carregar, self.ouvir_uma = registro, carregar, ouvir_uma
        self.pedidos: queue.Queue = queue.Queue()
        self.estados: dict[str, dict] = {}
        self.duracoes: list[float] = []
        self.motor, self.falha = None, None

    def ligar(self) -> None:
        threading.Thread(target=self.trabalhar, daemon=True).start()

    def trabalhar(self) -> None:
        while True:
            try:
                pedido = self.pedidos.get(timeout=OCIOSO_S)
            except queue.Empty:
                self.soltar()
                continue
            self.atender(pedido)

    def soltar(self) -> None:
        self.motor = None
        gc.collect()

    def aquecer(self) -> None:
        self.falha = None
        try:
            self.motor = self.carregar(transcricao.THREADS)
        except transcricao.ErroDeTranscricao as erro:
            self.falha = str(erro)

    def pedir(self, pedido: dict) -> None:
        self.estados[pedido["id"]] = {"estado": "na fila", "desde": time.time()}
        self.pedidos.put(pedido)

    def atender(self, pedido: dict) -> None:
        inicio = time.time()
        self.estados[pedido["id"]] = {"estado": "ouvindo", "desde": inicio}
        if self.motor is None:
            self.aquecer()
        if self.falha:
            self.estados[pedido["id"]] = {"estado": "erro", "erro": self.falha}
            return
        try:
            resultado = self.ouvir_uma(self.motor, pedido)
        except (audio.ErroDeAudio, transcricao.ErroDeTranscricao) as erro:
            self.estados[pedido["id"]] = {"estado": "erro", "erro": str(erro)}
            return
        linha = {
            "id": pedido["id"], "quando": pedido["quando"], "arquivo": Path(pedido["gravacao"]).name,
            "passo": pedido["passo"], "partes": pedido["partes"], **resultado,
        }
        with self.registro.open("a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(linha, ensure_ascii=False) + "\n")
        self.duracoes.append(time.time() - inicio)
        self.estados[pedido["id"]] = {"estado": "pronto", "resultado": linha}

    def estado(self, identidade: str) -> dict | None:
        atual = self.estados.get(identidade)
        if atual is None:
            return None
        saida = {c: v for c, v in atual.items() if c != "desde"}
        if "desde" in atual:
            saida["ha_s"] = round(time.time() - atual["desde"], 1)
        if self.duracoes:
            saida["costuma_s"] = round(sorted(self.duracoes)[len(self.duracoes) // 2], 1)
        return saida
