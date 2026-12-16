import json
import os
import time
from dataclasses import dataclass
from typing import Optional

from scripts.video import acustica, audio, enfase, fala, gramatica, limiares, prosodia, roteiro, transcricao
from scripts.video.registro import FERRAMENTA

CAMPOS = (
    "palavras", "fala_s", "ppm", "recomecos", "recomecos_n", "limpo_max", "limpo_mediana", "clareza_pct",
    "pausas_05", "silencios_30", "enfase_pct", "termos", "trocas", "gramatica",
    "pausas_no_lugar_pct", "contorno_pct", "tom_faixa_st", "prosodia",
)
SEM_FORTES = "sem palavras fortes: passe --prosodia roteiro/prosodia.json ou --fortes palavra,palavra"
SEM_ROTEIRO = "sem roteiro: passe --roteiro arquivo.txt, o texto das frases que ele devia dizer"
SEM_TERMOS = "sem lista de termos da parte: passe --termos termo,termo (cada um precisa estar no roteiro)"
SEM_VIZINHAS = "nenhuma palavra forte do trecho tem vizinhas medidas para comparar"
SEM_FALA = "sem fala transcrita no trecho"
ETAPAS = ("extracao", "transcricao", "acustica", "prosodia")
MOTIVOS_DOS_NULOS = {
    "limpo_max": "todo trecho do bloco tem recomeço",
    "limpo_mediana": "todo trecho do bloco tem recomeço",
    "clareza_pct": "a transcrição não trouxe a certeza de cada palavra",
}


@dataclass
class Opcoes:
    faixa: int = 1
    inicio: float = 0.0
    fim: Optional[float] = None
    threads: int = transcricao.THREADS
    fortes: tuple = ()
    roteiro: str = ""
    termos: tuple = ()
    prosodia: tuple = ()


def anuladas(motivo):
    return {**{campo: None for campo in CAMPOS}, "erro": {campo: motivo for campo in CAMPOS}}


def calcular_enfase(entradas, fortes):
    if not fortes:
        return None, SEM_FORTES
    falhas = [e["erro_acustico"] for e in entradas if e["erro_acustico"]]
    if falhas:
        return None, falhas[0]
    valor = enfase.enfase_pct([e["palavras"] for e in entradas], fortes)
    return valor, (None if valor is not None else SEM_VIZINHAS)


def calcular_roteiro(entradas, opcoes):
    if not opcoes.roteiro:
        return {"termos": (None, SEM_ROTEIRO), "trocas": (None, SEM_ROTEIRO)}
    previstas = roteiro.formas_do_texto(opcoes.roteiro)
    ditas = [d for d in (roteiro.formas_das_palavras(e["palavras"]) for e in entradas) if d]
    trocas = roteiro.trocas(previstas, ditas)
    if not opcoes.termos:
        return {"termos": (None, SEM_TERMOS), "trocas": (trocas, None)}
    try:
        return {"termos": (roteiro.termos(previstas, ditas, opcoes.termos), None), "trocas": (trocas, None)}
    except ValueError as falha:
        return {"termos": (None, str(falha)), "trocas": (trocas, None)}


def calcular_prosodia(entradas, opcoes):
    medidas = prosodia.agregar([f for e in entradas for f in e.get("frases", ())])
    if not opcoes.prosodia:
        medidas = {campo: (None, prosodia.SEM_MAPA) for campo in medidas}
    if opcoes.fortes or not opcoes.prosodia:
        del medidas["enfase_pct"]
    return medidas


def medidas_de(entradas, opcoes):
    grupos = [e["palavras"] for e in entradas]
    if sum(fala.tempo_de_fala(g) for g in grupos) <= 0:
        return anuladas(SEM_FALA)
    medidas = fala.medidas_de_fala(grupos)
    medidas["gramatica"] = gramatica.por_mil_palavras(grupos)
    medidas["enfase_pct"], motivo = calcular_enfase(entradas, opcoes.fortes)
    erros = {c: m for c, m in MOTIVOS_DOS_NULOS.items() if medidas[c] is None}
    if motivo:
        erros["enfase_pct"] = motivo
    for campo, (valor, motivo_do_campo) in {**calcular_roteiro(entradas, opcoes), **calcular_prosodia(entradas, opcoes)}.items():
        medidas[campo] = valor
        if motivo_do_campo:
            erros[campo] = motivo_do_campo
        else:
            erros.pop(campo, None)
    return {**medidas, **({"erro": erros} if erros else {})}


def cronometrar(segundos, etapa, funcao, *argumentos):
    inicio = time.monotonic()
    valor = funcao(*argumentos)
    segundos[etapa] = round(time.monotonic() - inicio, 2)
    return valor


def anexar_acustica(palavras, wav, inicio):
    try:
        acustica.anexar(palavras, wav, inicio)
    except acustica.ErroAcustico as falha:
        return str(falha)
    return None


def processar_arquivo(arquivo, motor, opcoes, pasta):
    segundos = {}
    trecho = (opcoes.inicio, opcoes.fim)
    wav = cronometrar(segundos, "extracao", audio.extrair, arquivo, os.path.join(pasta, "voz.wav"), opcoes.faixa, trecho)
    ditas = cronometrar(segundos, "transcricao", transcricao.transcrever, motor, wav, opcoes.inicio)
    palavras = fala.sem_anuncio_de_tomada(ditas)
    erro = cronometrar(segundos, "acustica", anexar_acustica, palavras, wav, opcoes.inicio)
    frases = cronometrar(segundos, "prosodia", prosodia.avaliar, palavras, opcoes.prosodia)
    return {
        "arquivo": arquivo, "trecho": list(trecho), "erro_acustico": erro, "palavras": palavras, "frases": frases,
        "segundos": segundos,
    }


def entradas_de(arquivos, opcoes):
    motor = transcricao.carregar_modelo(opcoes.threads)
    with audio.pasta_de_trabalho() as pasta:
        return [processar_arquivo(a, motor, opcoes, pasta) for a in arquivos]


def resultado(entradas, opcoes):
    por_arquivo = [{**e, "medidas": medidas_de([e], opcoes)} for e in entradas]
    return {
        "ferramenta": FERRAMENTA,
        "modelo": transcricao.MODELO,
        "modelo_revisao": transcricao.REVISAO,
        "faixa_de_audio": opcoes.faixa,
        "medidas": medidas_de(entradas, opcoes),
        "limiares": limiares.LIMIARES,
        "segundos": {etapa: round(sum(e["segundos"][etapa] for e in entradas), 2) for etapa in ETAPAS},
        "arquivos": por_arquivo,
    }


def medir(arquivos, opcoes):
    try:
        entradas = entradas_de(arquivos, opcoes)
    except (audio.ErroDeAudio, transcricao.ErroDeTranscricao) as falha:
        return {"ferramenta": FERRAMENTA, "medidas": anuladas(str(falha)), "arquivos": []}
    return resultado(entradas, opcoes)


def nativo(valor):
    if hasattr(valor, "item"):
        return valor.item()
    raise TypeError(f"{type(valor).__name__} não vai para o JSON")


def escrever(resultado, destino):
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    with open(destino, "w", encoding="utf-8") as arquivo:
        json.dump(resultado, arquivo, ensure_ascii=False, indent=1, default=nativo)
        arquivo.write("\n")
