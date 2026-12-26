import argparse
import io
import os
import subprocess
import sys
import tempfile
import wave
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
SO_PELO_DESCRITOR = ("-protocol_whitelist", "fd", "-i", "fd:")
CONVERTER_SEM_O_AV = ("ffmpeg", "-v", "error", *SO_PELO_DESCRITOR, "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1")


class AudioRuim(Exception):
    pass


def _guardados(pasta):
    return pasta / "bruto" / f"{BRUTO}.jsonl"


def _quais_falharam(pasta):
    return pasta / "bruto" / f"{BRUTO}-falhou.jsonl"


def _ja_marcados(registros):
    return {(registro["id"].removesuffix(f":{registro.get('som')}"), registro.get("som")) for registro in registros}


def _chaves(registro, som):
    mensagem = (registro.get("conversa"), registro["data"][:16], registro.get("autor"), som)
    return {(registro["id"].removesuffix(f":{som}"), som), mensagem}


def _ouvidos(registros):
    return {chave for registro in registros for chave in _chaves(registro, registro.get("som"))}


def falharam(pasta):
    return _ja_marcados(guarda.ler(_quais_falharam(pasta)))


def _marcar_falha(pasta, registro, som):
    marca = {**{campo: registro[campo] for campo in guarda.CAMPOS}, "id": f"{registro['id']}:{som}", "som": som, "texto": ""}
    return guarda.acrescentar(_quais_falharam(pasta), [marca])


def _nos_pacotes(pasta):
    for caminho, conversa in whatsapp_entrada.pacotes(pasta):
        try:
            with zipfile.ZipFile(caminho) as pacote:
                membros = {Path(item.filename).name: item for item in pacote.infolist()}
            audios = whatsapp_entrada.audios(pasta, caminho, conversa)
        except whatsapp.ESTRAGADO:
            continue
        achados = [(membros[anexo], registro) for anexo, registro in audios if anexo in membros]
        yield caminho, [(item.filename, registro, f"{item.CRC:08x}{item.file_size:x}") for item, registro in achados]


def pendentes(pasta):
    vistos = _ouvidos(guarda.ler(_guardados(pasta)))
    for caminho, audios in _nos_pacotes(pasta):
        for membro, registro, som in audios:
            chaves = _chaves(registro, som)
            if vistos.isdisjoint(chaves):
                vistos |= chaves
                yield caminho, membro, registro, som


def _amostras(som):
    import numpy

    with tempfile.TemporaryFile() as arquivo:
        arquivo.write(som)
        arquivo.seek(0)
        feito = subprocess.run(CONVERTER_SEM_O_AV, stdin=arquivo, capture_output=True, check=False, timeout=300)
    if feito.returncode < 0 or feito.returncode == 127:
        raise OSError("o ffmpeg não chegou a converter")
    if feito.returncode or feito.stderr or not feito.stdout:
        raise AudioRuim
    return numpy.frombuffer(feito.stdout, dtype=numpy.int16).astype(numpy.float32) / 32768


def _conferir_o_conversor():
    silencio = io.BytesIO()
    with wave.open(silencio, "wb") as arquivo:
        arquivo.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        arquivo.writeframes(bytes(3200))
    try:
        _amostras(silencio.getvalue())
    except AudioRuim as erro:
        raise RuntimeError("o ffmpeg daqui não converte áudio") from erro


def _ouvir(motor, som):
    trechos, _ = motor.transcribe(_amostras(som), vad_filter=True, condition_on_previous_text=False)
    return " ".join(trecho.text.strip() for trecho in trechos).strip()


def _guardar(pasta, registro, som, texto):
    ocupado = any(numero == registro["id"] for numero, _ in _ja_marcados(guarda.ler(_guardados(pasta))))
    numero = f"{registro['id']}:{som}" if ocupado else registro["id"]
    guarda.acrescentar(_guardados(pasta), [{**registro, "id": numero, "som": som, "texto": texto}])


def transcrever(pasta, motor, lote=LOTE):
    feitos = falhas = 0
    for caminho, membro, registro, som in list(pendentes(pasta)):
        if feitos == lote:
            return feitos, falhas, True
        try:
            with zipfile.ZipFile(caminho) as pacote:
                texto = _ouvir(motor, pacote.read(membro))
        except AudioRuim:
            falhas += _marcar_falha(pasta, registro, som)
            print("audios: um áudio não foi lido (AudioRuim)")
            continue
        except Exception as erro:
            falhas += 1
            print(f"audios: um áudio ficou para a próxima rodada ({type(erro).__name__})")
            continue
        _guardar(pasta, registro, som, pessoa.sem_dado_de_pessoa(texto))
        feitos += 1
    return feitos, falhas, False


def _copiar(origem, destino, fora):
    with zipfile.ZipFile(origem) as velho, zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as pacote:
        for item in velho.infolist():
            if item.filename not in fora:
                pacote.writestr(item, velho.read(item))


def _sem_os_membros(pasta, caminho, membros):
    novo = pasta / ".pacote.novo"
    try:
        with open(novo, "wb", opener=lambda nome, modos: os.open(nome, modos, 0o600)) as arquivo:
            _copiar(caminho, arquivo, membros)
        os.replace(novo, caminho)
    finally:
        novo.unlink(missing_ok=True)


def apagar(pasta):
    com_texto = _ouvidos(registro for registro in guarda.ler(_guardados(pasta)) if registro["texto"])
    apagados = estragados = 0
    for caminho, audios in list(_nos_pacotes(pasta)):
        citado = defaultdict(list)
        for membro, registro, som in audios:
            citado[membro].append(_chaves(registro, som))
        lidos = {membro for membro, quais in citado.items() if all(chaves & com_texto for chaves in quais)}
        if lidos:
            try:
                _sem_os_membros(pasta, caminho, lidos)
            except whatsapp.ESTRAGADO:
                estragados += 1
                continue
            apagados += len(lidos)
    return apagados, estragados


def main(argumentos=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor.audio", description="chamado pelo coletor, pela fila do pesado")
    analisador.add_argument("pasta", type=Path)
    pasta = analisador.parse_args(argumentos).pasta
    _conferir_o_conversor()
    feitos, falhas, sobram = transcrever(pasta, modelo.carregar(THREADS))
    print(f"audios: {feitos} transcritos")
    if sobram:
        return SOBRAM_COM_FALHA if falhas else SOBRAM
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
