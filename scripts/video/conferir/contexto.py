from pathlib import Path

from scripts.video.conferir import cortes, janelas
from scripts.video.conferir.base import ErroDeConferencia, atraso_do_som, decodificar_som, nivel_db, sondar
from scripts.video.conferir.medicao import RelatorioMedido
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.parte import Parte


class Conferencia:
    def __init__(self, video, opcoes):
        self.video = Path(video)
        self.op = opcoes
        self.rel = RelatorioMedido()
        self.cache = {}
        self.janelas = janelas.abrir(opcoes, self.video)
        self.parte = self._parte(opcoes)
        if self.parte is not None:
            self.parte.pasta_do_cache = opcoes.cache
            if opcoes.cache and not opcoes.experimentais and cortes.usa_plano(opcoes.fase, opcoes.so):
                cortes.plano_da_parte(self.parte)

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
        return self.lembrar("db", lambda: nivel_db(self.voz()))

    def duracao(self):
        return float(self.sonda()["format"]["duration"])

    def quer(self, grupo):
        return not self.op.so or grupo in self.op.so
