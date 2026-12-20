import json
import os
from datetime import datetime

from scripts.video import candidatas_limiares as limiares
from scripts.video import candidatas_texto as texto
from scripts.video.candidatas_divisao import dividir
from scripts.video.candidatas_limiares import (
    COBERTURA_MINIMA,
    COMPLETA_PCT,
    PAUSA_S,
    SILENCIO_S,
)
from scripts.video import sujeira
from scripts.video.registro import FERRAMENTA

LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def trechos_de_fala(palavras, pausa=PAUSA_S):
    achados, atual = [], []
    for p in sorted(palavras, key=lambda p: p["inicio"]):
        if atual and p["inicio"] - atual[-1]["fim"] >= pausa:
            achados.append(atual)
            atual = []
        atual.append(p)
    return achados + ([atual] if atual else [])


class Acumulador:
    def __init__(self, vocab):
        self.vocab = vocab
        self.feitas = []
        self.atual = None
        self.pendentes = []

    def fechar(self):
        if self.atual:
            self.feitas.append(self.atual)
        self.atual, self.pendentes = None, []

    def cabe(self, frase, trecho):
        a = self.atual
        return bool(a) and a["frase"] == frase and not a["fechada"] and trecho[0]["inicio"] - a["trechos"][-1][-1]["fim"] <= SILENCIO_S

    def receber(self, frase, trecho):
        if frase is None:
            self.pendentes += [trecho] if self.atual else []
            return
        if self.cabe(frase, trecho):
            self.atual["trechos"] += self.pendentes + [trecho]
            self.pendentes = []
        else:
            self.fechar()
            self.atual = {"frase": frase, "trechos": [trecho], "fechada": False}
        previstas = self.vocab.frases[frase]
        self.atual["fechada"] = texto.fecha_a_frase(previstas, self.vocab.formas_ditas(trecho))

    def concluir(self):
        self.fechar()
        return self.feitas


def palavras_da_tentativa(bruta):
    return [p for trecho in bruta["trechos"] for p in trecho]


def sujeira_da(palavras, frase):
    achados = sujeira.duros(sujeira.achar(sujeira.do_ouvido(palavras), frase))
    return [{k: a[k] for k in ("tipo", "s", "e", "texto")} for a in achados]


def tentativa_de(bruta, vocab, letra, frase=""):
    palavras = palavras_da_tentativa(bruta)
    previstas, ditas = vocab.frases[bruta["frase"]], vocab.formas_ditas(palavras)
    certezas = [p["certeza"] for p in palavras if p.get("certeza") is not None]
    cobertura = texto.cobertura(vocab, previstas, ditas)
    completa = texto.fecha_a_frase(previstas, ditas) and 100 * cobertura >= COMPLETA_PCT
    return {
        "letra": letra,
        "inicio": palavras[0]["inicio"],
        "fim": palavras[-1]["fim"],
        "texto_transcrito": " ".join(p["palavra"] for p in palavras),
        "confianca_media": round(sum(certezas) / len(certezas), 3) if certezas else None,
        "cobertura_pct": round(100 * cobertura),
        "completa": completa,
        "estado": "boa" if completa else "ouvir",
        "sujeira": sujeira_da(palavras, frase),
    }


def agrupar(frases, palavras, vocab):
    acumulador = Acumulador(vocab)
    for trecho in trechos_de_fala(palavras):
        for frase, parte in dividir(vocab, trecho):
            acumulador.receber(frase, parte)
    por_frase = {f["id"]: [] for f in frases}
    for bruta in acumulador.concluir():
        previstas, ditas = vocab.frases[bruta["frase"]], vocab.formas_ditas(palavras_da_tentativa(bruta))
        if texto.cobertura(vocab, previstas, ditas) >= COBERTURA_MINIMA:
            por_frase[frases[bruta["frase"]]["id"]].append(bruta)
    return por_frase


def letra_da(posicao):
    return LETRAS[posicao] if posicao < len(LETRAS) else f"T{posicao + 1}"


def encontrar(frases, palavras, arquivo=None, fonte=None):
    vocab = texto.Vocabulario([f["frase"] for f in frases])
    por_frase = agrupar(frases, palavras, vocab)
    cenas = []
    for frase in frases:
        brutas = sorted(por_frase[frase["id"]], key=lambda b: palavras_da_tentativa(b)[0]["inicio"])
        tentativas = [tentativa_de(b, vocab, letra_da(i), frase["frase"]) for i, b in enumerate(brutas)]
        cenas.append({**frase, "tentativas": tentativas})
    return {
        "ferramenta": FERRAMENTA,
        "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
        "arquivo": arquivo,
        "fonte_transcricao": fonte,
        "limiares": limiares.todos(),
        "frases_total": len(frases),
        "tentativas_total": sum(len(c["tentativas"]) for c in cenas),
        "frases_sem_tentativa": [c["id"] for c in cenas if not c["tentativas"]],
        "cenas": cenas,
    }


def escrever(resultado, destino):
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    with open(destino, "w", encoding="utf-8") as arquivo:
        json.dump(resultado, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")


def resumo(resultado):
    linhas = [f"{resultado['frases_total']} frases, {resultado['tentativas_total']} tentativas"]
    sem = resultado["frases_sem_tentativa"]
    if sem:
        linhas.append(f"sem tentativa achada no texto ({len(sem)}): " + ", ".join(str(i) for i in sem))
    return "\n".join(linhas)

