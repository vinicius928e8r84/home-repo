import gc
import json
import os
import queue
import threading
import time

from scripts.video import acustica, audio, medir, transcricao
from scripts.video.prototipo_treino import comparar, config, curva


def curvas_e_previa(wav):
    curvas = acustica.curvas(acustica.carregar_som(wav))
    return curvas, curva.contorno(curvas)


def medir_palavras(ditas, curvas):
    for palavra in ditas:
        palavra.update(acustica.medir_palavra(curvas, palavra["inicio"], palavra["fim"]))


def contorno_da_parte(curvas, parte):
    if parte["inicio"] is None:
        return curva.contorno({"tom_t": [], "tom_hz": []})
    folga = config.FOLGA_DA_VOZ_S
    return curva.contorno(curvas, parte["tom_base_hz"], parte["inicio"] - folga, parte["fim"] + folga)


def medir_tentativa(motor, pedido, ao_ter_previa):
    segundos = {}
    with audio.pasta_de_trabalho() as pasta:
        wav = medir.cronometrar(segundos, "extracao", audio.extrair, pedido["gravacao"], os.path.join(pasta, "voz.wav"), 0)
        curvas, previa = medir.cronometrar(segundos, "contorno", curvas_e_previa, wav)
        ao_ter_previa(previa)
        ditas = medir.cronometrar(segundos, "transcricao", transcricao.transcrever, motor, wav)
        medir.cronometrar(segundos, "acustica", medir_palavras, ditas, curvas)
        resultado = medir.cronometrar(segundos, "comparacao", comparar.comparar, ditas, curvas, pedido)
        for parte in resultado.get("frases", []):
            parte["contorno"] = contorno_da_parte(curvas, parte)
    return {**resultado, "contorno": previa, "segundos": segundos}

OCIOSO_S = 120


class Fila:
    def __init__(self, carregar=transcricao.carregar_modelo, medir_uma=medir_tentativa):
        self.carregar, self.medir_uma = carregar, medir_uma
        self.pedidos, self.estados, self.duracoes = queue.Queue(), {}, []
        self.motor, self.falha = None, None

    def ligar(self):
        threading.Thread(target=self.trabalhar, daemon=True).start()

    def trabalhar(self):
        while True:
            try:
                pedido = self.pedidos.get(timeout=OCIOSO_S)
            except queue.Empty:
                self.soltar()
                continue
            self.atender(pedido)

    def soltar(self):
        self.motor = None
        gc.collect()

    def aquecer(self):
        self.falha = None
        try:
            self.motor = self.carregar(transcricao.THREADS)
        except transcricao.ErroDeTranscricao as erro:
            self.falha = str(erro)

    def pedir(self, pedido):
        self.estados[pedido["id"]] = {"estado": "na fila", "desde": time.time()}
        self.pedidos.put(pedido)

    def atender(self, pedido):
        inicio = time.time()
        self.estados[pedido["id"]] = {"estado": "medindo", "desde": inicio}
        if self.motor is None:
            self.aquecer()
        if self.falha:
            self.estados[pedido["id"]] = {"estado": "erro", "erro": self.falha}
            return
        try:
            resultado = self.medir_uma(self.motor, pedido, lambda previa: self.estados[pedido["id"]].update(previa=previa))
        except (audio.ErroDeAudio, transcricao.ErroDeTranscricao, acustica.ErroAcustico) as erro:
            self.estados[pedido["id"]] = {"estado": "erro", "erro": str(erro)}
            return
        linha = {"id": pedido["id"], "quando": pedido["quando"], "arquivo": os.path.basename(pedido["gravacao"]), **resultado}
        guardar(linha)
        self.duracoes.append(time.time() - inicio)
        self.estados[pedido["id"]] = {"estado": "pronto", "resultado": json.loads(json.dumps(linha, default=medir.nativo))}

    def estado(self, identidade):
        atual = self.estados.get(identidade)
        if atual is None:
            return None
        espera = {"ha_s": round(time.time() - atual["desde"], 1)} if "desde" in atual else {}
        costuma = {"costuma_s": round(sorted(self.duracoes)[len(self.duracoes) // 2], 1)} if self.duracoes else {}
        return {**{c: v for c, v in atual.items() if c != "desde"}, **espera, **costuma, "modelo_pronto": self.motor is not None}


def guardar(linha):
    with open(config.caminho("tentativas.jsonl"), "a", encoding="utf-8") as arquivo:
        arquivo.write(json.dumps(linha, ensure_ascii=False, default=medir.nativo) + "\n")


def guardadas():
    destino = config.caminho("tentativas.jsonl")
    if not os.path.exists(destino):
        return []
    with open(destino, encoding="utf-8") as arquivo:
        return [json.loads(linha) for linha in arquivo if linha.strip()]
