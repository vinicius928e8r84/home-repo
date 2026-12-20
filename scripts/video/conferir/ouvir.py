import json
import os
import wave

from scripts.video import audio, fala, medir, prosodia, transcricao, transcricao_trechos
from scripts.video.conferir import cache
from scripts.video.conferir.base import ErroDeConferencia, atraso_do_som, sondar


def adiar_wav(caminho, atraso):
    with wave.open(caminho) as w:
        parametros, dados = w.getparams(), w.readframes(w.getnframes())
    vazio = b"\0" * (int(round(atraso * parametros.framerate)) * parametros.sampwidth * parametros.nchannels)
    with wave.open(caminho, "wb") as w:
        w.setparams(parametros)
        w.writeframes(vazio + dados)


def ouvir_o_video(video, mapa, threads, pasta_de_trechos=""):
    atraso = atraso_do_som(sondar(video))
    try:
        motor = transcricao.carregar_modelo(threads)
        with audio.pasta_de_trabalho() as pasta:
            wav = audio.extrair(str(video), os.path.join(pasta, "voz.wav"), 0, (0.0, None))
            if atraso > 0:
                adiar_wav(wav, atraso)
            if pasta_de_trechos:
                ditas, _ = transcricao_trechos.transcrever_em_trechos(motor, wav, pasta_de_trechos, pasta)
            else:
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


def ouvido_guardado(video, mapa, op):
    pasta = getattr(op, "cache", "")
    if op.ouvido or not pasta:
        return ouvido(video, mapa, op.threads, op.ouvido)
    assinatura = cache.assinatura_do_codigo(__file__)
    return cache.lembrar_json(pasta, cache.identidade_do_audio(video), ("ouvido", atraso_do_som(sondar(video)), list(mapa), assinatura), lambda: ouvir_o_video(video, mapa, op.threads, pasta))
