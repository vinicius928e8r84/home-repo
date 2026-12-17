import array
import math
import os
import wave

from scripts.video import audio
from scripts.video.ensaio import config

PISO_DB = -120.0


def para_wav(arquivo, destino):
    return audio.extrair(arquivo, destino, faixa=0)


def amostras(caminho_wav):
    with wave.open(caminho_wav, "rb") as w:
        quadros = array.array("h")
        quadros.frombytes(w.readframes(w.getnframes()))
        return quadros, w.getframerate()


def db_do_quadro(quadro):
    soma = sum(a * a for a in quadro)
    rms = math.sqrt(soma / len(quadro)) if quadro else 0.0
    return 20 * math.log10(rms / 32768) if rms > 0 else PISO_DB


def envelope(caminho_wav):
    corte = config.LIMIARES["corte"]
    dados, taxa = amostras(caminho_wav)
    janela, passo = int(taxa * corte["janela_s"]), int(taxa * corte["passo_s"])
    db = [db_do_quadro(dados[i:i + janela]) for i in range(0, max(len(dados) - janela, 0) + 1, passo)]
    return {"wav": caminho_wav, "db": db, "passo_s": corte["passo_s"], "janela_s": corte["janela_s"], "duracao_s": len(dados) / taxa}


def do_audio(arquivo, pasta_de_trabalho):
    wav = os.path.join(pasta_de_trabalho, os.path.basename(arquivo) + ".wav")
    para_wav(arquivo, wav)
    return envelope(wav)
