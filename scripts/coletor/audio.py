import argparse
import os
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

from scripts.coletor import guarda, pessoa, whatsapp, whatsapp_entrada
from scripts.video.gravar import modelo
from scripts.video.transcricao import THREADS

BRUTO = "whatsapp-audio"
LOTE = 50
SOBRAM = 3
SOBRAM_COM_FALHA = 4
SO_PELO_PIPE = ("-protocol_whitelist", "cache,pipe", "-i", "cache:pipe:0")
CONVERTER_SEM_O_AV = ("ffmpeg", "-v", "error", *SO_PELO_PIPE, "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1")


def _guardados(pasta):
    return pasta / "bruto" / f"{BRUTO}.jsonl"


def _quais_falharam(pasta):
    return pasta / "bruto" / f"{BRUTO}-falhou.jsonl"


def falharam(pasta):
    return {registro["id"] for registro in guarda.ler(_quais_falharam(pasta))}


def _marcar_falha(pasta, registro):
    marca = {**{campo: registro[campo] for campo in guarda.CAMPOS}, "texto": ""}
    return guarda.acrescentar(_quais_falharam(pasta), [marca])


def _nos_pacotes(pasta):
    for caminho, conversa in whatsapp_entrada.pacotes(pasta):
        try:
            with zipfile.ZipFile(caminho) as pacote:
                membros = {Path(nome).name: nome for nome in pacote.namelist()}
            audios = whatsapp_entrada.audios(pasta, caminho, conversa)
        except whatsapp.ESTRAGADO:
            continue
        yield caminho, [(membros[anexo], registro) for anexo, registro in audios if anexo in membros]


def pendentes(pasta):
    vistos = {registro["id"] for registro in guarda.ler(_guardados(pasta))}
    for caminho, audios in _nos_pacotes(pasta):
        for membro, registro in audios:
            if registro["id"] not in vistos:
                vistos.add(registro["id"])
                yield caminho, membro, registro


def _amostras(som):
    import numpy

    bruto = subprocess.run(CONVERTER_SEM_O_AV, input=som, capture_output=True, check=True, timeout=300).stdout
    return numpy.frombuffer(bruto, dtype=numpy.int16).astype(numpy.float32) / 32768


def _ouvir(motor, som):
    trechos, _ = motor.transcribe(_amostras(som), vad_filter=True, condition_on_previous_text=False)
    return " ".join(trecho.text.strip() for trecho in trechos).strip()


def transcrever(pasta, motor, lote=LOTE):
    feitos = falhas = 0
    for caminho, membro, registro in list(pendentes(pasta)):
        if feitos == lote:
            return feitos, falhas, True
        try:
            with zipfile.ZipFile(caminho) as pacote:
                texto = _ouvir(motor, pacote.read(membro))
        except Exception as erro:
            falhas += _marcar_falha(pasta, registro)
            print(f"audios: um áudio não foi lido ({type(erro).__name__})")
            continue
        guarda.acrescentar(_guardados(pasta), [{**registro, "texto": pessoa.sem_dado_de_pessoa(texto)}])
        feitos += 1
    return feitos, falhas, False


def _copiar(origem, destino, fora):
    with zipfile.ZipFile(origem) as velho, zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as pacote:
        for item in velho.infolist():
            if item.filename not in fora:
                pacote.writestr(item, velho.read(item))


def _sem_os_membros(pasta, caminho, membros):
    novo = pasta / ".pacote.novo"
    with open(novo, "wb", opener=lambda nome, modos: os.open(nome, modos, 0o600)) as arquivo:
        _copiar(caminho, arquivo, membros)
    os.replace(novo, caminho)


def apagar(pasta):
    com_texto = {registro["id"] for registro in guarda.ler(_guardados(pasta)) if registro["texto"]}
    apagados = 0
    for caminho, audios in list(_nos_pacotes(pasta)):
        ids = defaultdict(set)
        for membro, registro in audios:
            ids[membro].add(registro["id"])
        lidos = {membro for membro, quais in ids.items() if quais <= com_texto}
        if lidos:
            _sem_os_membros(pasta, caminho, lidos)
            apagados += len(lidos)
    return apagados


def main(argumentos=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor.audio", description="chamado pelo coletor, pela fila do pesado")
    analisador.add_argument("pasta", type=Path)
    pasta = analisador.parse_args(argumentos).pasta
    feitos, falhas, sobram = transcrever(pasta, modelo.carregar(THREADS))
    print(f"audios: {feitos} transcritos")
    if sobram:
        return SOBRAM_COM_FALHA if falhas else SOBRAM
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
