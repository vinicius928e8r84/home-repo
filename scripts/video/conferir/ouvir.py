import json
import os

from scripts.video import audio, fala, medir, prosodia, transcricao
from scripts.video.conferir.base import ErroDeConferencia


def ouvir_o_video(video, mapa, threads):
    try:
        motor = transcricao.carregar_modelo(threads)
        with audio.pasta_de_trabalho() as pasta:
            wav = audio.extrair(str(video), os.path.join(pasta, "voz.wav"), 0, (0.0, None))
            ditas = transcricao.transcrever(motor, wav, 0.0)
            palavras = fala.sem_anuncio_de_tomada(ditas)
            erro = medir.anexar_acustica(palavras, wav, 0.0)
    except (audio.ErroDeAudio, transcricao.ErroDeTranscricao) as falha:
        raise ErroDeConferencia(str(falha)) from falha
    return {"ditas": len(ditas), "palavras": palavras, "erro_acustico": erro, "frases": prosodia.avaliar(palavras, mapa)}


def ouvido(video, mapa, threads, cache):
    if cache and os.path.isfile(cache):
        with open(cache, encoding="utf-8") as arquivo:
            return json.load(arquivo)
    feito = ouvir_o_video(video, mapa, threads)
    if cache:
        medir.escrever(feito, cache)
    return feito


def medidas_do_ouvido(ouvido_, mapa, texto):
    opcoes = medir.Opcoes(0, 0.0, None, 2, (), texto, (), tuple(mapa))
    entrada = {"palavras": ouvido_["palavras"], "frases": ouvido_["frases"], "erro_acustico": ouvido_["erro_acustico"]}
    return medir.medidas_de([entrada], opcoes)
