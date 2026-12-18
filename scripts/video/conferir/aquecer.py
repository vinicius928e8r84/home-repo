import os
import tempfile
from pathlib import Path

from scripts.video.conferir import ouvir, principal
from scripts.video.conferir.base import FF, ErroDeConferencia, rodar
from scripts.video.conferir.contexto import Conferencia
from scripts.video.montar.plano import plano
from scripts.video.montar.velocidade import saida


def comando_do_som_final(P, destino):
    _, total = plano(P)
    return FF + ["-y", "-i", str(P.trab / "som.wav"), "-vn", *P.pd.codificacao.final_audio, "-movflags", "+faststart", "-t", f"{saida(P, total):.3f}", str(destino)]


def som_final(P, destino):
    if not (P.trab / "som.wav").is_file():
        raise ErroDeConferencia(f"falta {P.trab / 'som.wav'}: rode o montar som antes de aquecer")
    if rodar(comando_do_som_final(P, destino), cwd=str(P.trab)).returncode:
        raise ErroDeConferencia("não consegui codificar o som final de som.wav")
    return destino


def aquecer_a_fala(c, op):
    with tempfile.TemporaryDirectory() as pasta:
        destino = som_final(c.parte, Path(pasta) / "som-final.m4a")
        mapa = tuple(op.prosodia) or principal.mapa_do_roteiro(c.parte)
        ouvir.ouvido_guardado(destino, mapa, op)
        Conferencia(destino, op).db()


def aquecer_o_video(c):
    principal.varredura_do_mapa(c)
    if c.parte is not None:
        principal.amostra_da_imagem(c)


def aquecer(video, op):
    c = Conferencia(video or "", op)
    if c.parte is None:
        raise ErroDeConferencia("aquecer precisa de --parte e --raiz: o som final vem do som.wav do montar")
    if not op.cache:
        raise ErroDeConferencia("aquecer sem cache não guarda nada")
    aquecer_a_fala(c, op)
    if video and os.path.isfile(video):
        aquecer_o_video(c)
