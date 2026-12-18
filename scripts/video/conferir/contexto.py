from pathlib import Path

from scripts.video.conferir import base, cache
from scripts.video.conferir.base import ErroDeConferencia, Relatorio, atraso_do_som, decodificar_som, nivel_db, sondar
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.parte import Parte


class Conferencia:
    def __init__(self, video, opcoes):
        self.video = Path(video)
        self.op = opcoes
        self.rel = Relatorio()
        self.cache = {}
        self.parte = self._parte(opcoes)

    @staticmethod
    def _parte(opcoes):
        if not opcoes.parte:
            return None
        try:
            return Parte(opcoes.parte, opcoes.raiz)
        except (ErroDeMontagem, OSError, KeyError, ValueError) as erro:
            raise ErroDeConferencia(f"não consegui ler a lista de cortes {opcoes.parte}: {erro}") from erro

    def lembrar(self, chave, fazer):
        if chave not in self.cache:
            self.cache[chave] = fazer()
        return self.cache[chave]

    def sonda(self):
        return self.lembrar("sonda", lambda: sondar(self.video))

    def estereo(self):
        return self.lembrar("estereo", lambda: decodificar_som(self.video, 2, atraso_do_som(self.sonda())))

    def voz(self):
        return self.lembrar("voz", lambda: self.estereo().mean(axis=1))

    def db(self):
        return self.lembrar("db", self.db_guardado)

    def db_guardado(self):
        import numpy as np

        pasta = getattr(self.op, "cache", "")
        if not pasta:
            return nivel_db(self.voz())
        dados = ("db", atraso_do_som(self.sonda()), cache.assinatura_do_codigo(base))
        return np.array(cache.lembrar_json(pasta, cache.identidade_do_audio(self.video), dados, lambda: nivel_db(self.voz()).tolist()), dtype=np.float64)

    def duracao(self):
        return float(self.sonda()["format"]["duration"])

    def quer(self, grupo):
        return not self.op.so or grupo in self.op.so
