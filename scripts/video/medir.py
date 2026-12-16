import json
import os
from dataclasses import dataclass
from typing import Optional

from scripts.video import acustica, audio, enfase, fala, gramatica, transcricao
from scripts.video.registro import FERRAMENTA

CAMPOS = (
    "palavras", "fala_s", "ppm", "recomecos", "recomecos_n", "limpo_max", "limpo_mediana", "clareza_pct",
    "pausas_05", "silencios_30", "enfase_pct", "gramatica",
)
SEM_FORTES = "sem palavras fortes: o mapa de prosódia ainda não existe; passe --fortes palavra,palavra"
SEM_VIZINHAS = "nenhuma palavra forte do trecho tem vizinhas medidas para comparar"
SEM_FALA = "sem fala transcrita no trecho"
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
    modelo: str = transcricao.MODELO
    threads: int = transcricao.THREADS
    fortes: tuple = ()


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


def medidas_de(entradas, fortes):
    grupos = [e["palavras"] for e in entradas]
    if not any(grupos) or fala.tempo_de_fala([p for g in grupos for p in g]) <= 0:
        return anuladas(SEM_FALA)
    medidas = fala.medidas_de_fala(grupos)
    medidas["gramatica"] = gramatica.por_mil_palavras(grupos)
    medidas["enfase_pct"], motivo = calcular_enfase(entradas, fortes)
    erros = {c: m for c, m in MOTIVOS_DOS_NULOS.items() if medidas[c] is None}
    if motivo:
        erros["enfase_pct"] = motivo
    return {**medidas, **({"erro": erros} if erros else {})}


def processar_arquivo(arquivo, motor, opcoes, pasta):
    wav = audio.extrair(arquivo, os.path.join(pasta, "voz.wav"), opcoes.faixa, (opcoes.inicio, opcoes.fim))
    palavras = fala.sem_anuncio_de_tomada(transcricao.transcrever(motor, wav, opcoes.inicio))
    erro = None
    try:
        acustica.anexar(palavras, wav, opcoes.inicio)
    except acustica.ErroAcustico as falha:
        erro = str(falha)
    return {
        "arquivo": arquivo, "trecho": [opcoes.inicio, opcoes.fim], "erro_acustico": erro, "palavras": palavras,
    }


def entradas_de(arquivos, opcoes):
    motor = transcricao.carregar_modelo(opcoes.modelo, opcoes.threads)
    with audio.pasta_de_trabalho() as pasta:
        return [processar_arquivo(a, motor, opcoes, pasta) for a in arquivos]


def resultado(entradas, opcoes):
    por_arquivo = [{**e, "medidas": medidas_de([e], opcoes.fortes)} for e in entradas]
    return {
        "ferramenta": FERRAMENTA,
        "modelo": opcoes.modelo,
        "faixa_de_audio": opcoes.faixa,
        "medidas": medidas_de(entradas, opcoes.fortes),
        "arquivos": por_arquivo,
    }


def medir(arquivos, opcoes):
    try:
        entradas = entradas_de(arquivos, opcoes)
    except (audio.ErroDeAudio, transcricao.ErroDeTranscricao) as falha:
        return {"ferramenta": FERRAMENTA, "medidas": anuladas(str(falha)), "arquivos": []}
    return resultado(entradas, opcoes)


def escrever(resultado, destino):
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    with open(destino, "w", encoding="utf-8") as arquivo:
        json.dump(resultado, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")
