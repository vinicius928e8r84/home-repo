from scripts.video.conferir import cursor, fantasma, fundo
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


def medir_quadro(y):
    s = fundo.amostra(y)
    nivel, fracao = fundo.moda(s)
    if not fundo.quadro_de_mapa(nivel, fracao):
        return None
    _, caixa = cursor.achar_seta(y)
    return {"s": s, "nivel": nivel, "regioes": fundo.regioes(s, nivel), "vistos": fantasma.candidatos(s, nivel), "seta": caixa}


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
        medido = medir_quadro(y)
        if medido is not None:
            self.juntar(k, medido)

    def juntar(self, k, medido):
        self.de_mapa += 1
        self.por_quadro.append((k, medido["regioes"]))
        self.fantasmas.quadro(k, medido["s"], medido["nivel"], medido["vistos"])
        if medido["seta"] is not None:
            self.setas.append((k, medido["seta"]))

    def resultado(self):
        return {"taxa": self.taxa, "quadros": self.total, "de_mapa": self.de_mapa, "fundo": fundo.ligar(self.por_quadro, self.taxa), "fantasmas": self.fantasmas.fim(), "piscadas": self.fantasmas.piscadas(), "setas": self.setas}


def varrer(video, janelas=None, pedacos=1, pasta=""):
    if pedacos > 1:
        from scripts.video.conferir import varredura_pedacos
        return varredura_pedacos.varrer_em_pedacos(video, janelas, pedacos, pasta)
    v = Varredura(permite_as_janelas(janelas))
    for k, y in quadros_em_cinza(video, LIMITES["quadros"]["taxa"], 0.0, pasta):
        v.quadro(k, y)
    return v.resultado()
