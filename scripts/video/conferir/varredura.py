from scripts.video.conferir import cursor, fundo
from scripts.video.conferir.base import LIMITES
from scripts.video.conferir.cinza import quadros_em_cinza
from scripts.video.conferir.fantasma import Fantasmas


def janelas_de_mapa(P):
    from scripts.video.conferir.telas import esperado_no_video
    de_mapa = LIMITES["parada"]["telas_de_mapa"]
    return [(a, b) for a, b, conta in esperado_no_video(P) if conta in de_mapa]


def permite_as_janelas(janelas):
    if janelas is None:
        return None
    return lambda t: any(a <= t < b for a, b in janelas)


class Varredura:
    def __init__(self, permite=None):
        self.permite = permite
        self.taxa = LIMITES["quadros"]["taxa"]
        self.por_quadro, self.setas, self.fantasmas = [], [], Fantasmas(self.taxa)
        self.de_mapa = self.total = 0

    def quadro(self, k, y):
        self.total += 1
        if self.permite is not None and not self.permite(k / self.taxa):
            return
        s = fundo.amostra(y)
        nivel, fracao = fundo.moda(s)
        if not fundo.quadro_de_mapa(nivel, fracao):
            return
        self.de_mapa += 1
        self.por_quadro.append((k, fundo.regioes(s, nivel)))
        self.fantasmas.quadro(k, s, nivel)
        _, caixa = cursor.achar_seta(y)
        if caixa is not None:
            self.setas.append((k, caixa))

    def resultado(self):
        return {"taxa": self.taxa, "quadros": self.total, "de_mapa": self.de_mapa, "fundo": fundo.ligar(self.por_quadro, self.taxa), "fantasmas": self.fantasmas.fim(), "setas": self.setas}


def varrer(video, janelas=None):
    v = Varredura(permite_as_janelas(janelas))
    for k, y in quadros_em_cinza(video, LIMITES["quadros"]["taxa"]):
        v.quadro(k, y)
    return v.resultado()
