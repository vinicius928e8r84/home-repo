from scripts.video.montar.base import ErroDeMontagem, caminho_de
from scripts.video.montar.fases import cpu_do_processo, somar
from scripts.video.montar.imagem import abrir_rgb, fechar_rgb, ler_rgb, quantos_quadros


def _longe(ancora, s):
    de, ate = ancora[0], ancora[1]
    return 0.0 if de <= s <= ate else min(abs(s - de), abs(s - ate))


def hora_no_clipe(mapa, s):
    de, ate, clipe, *propria = min(mapa["ancoras"], key=lambda a: _longe(a, s))
    return max(0.0, clipe + (min(max(s, de), ate) - de) / float(propria[0] if propria else mapa.get("velocidade", 1.0)))


class MapaPronto:
    def __init__(self, P, mapa):
        self.pd, self.mapa = P.pd, mapa
        self.arq = caminho_de(P.raiz, mapa["arquivo"])
        if not self.arq.exists():
            raise ErroDeMontagem(f"mapa pronto da cena: nao achei {self.arq}")
        self.proc, self.proximo, self.atual = None, 0, None
        self.ultimo = quantos_quadros(self.arq) - 1

    def _abrir(self, indice):
        self.fechar()
        fps = self.pd.quadro.fps
        self.proc, self.proximo = abrir_rgb(self.pd, self.arq, max(0.0, (indice - 0.25) / fps)), indice

    def quadro(self, s):
        alvo = min(self.ultimo, int(round(hora_no_clipe(self.mapa, s) * self.pd.quadro.fps)))
        if self.proc is None or alvo < self.proximo - 1 or alvo > self.proximo + self.pd.quadro.fps:
            self._abrir(alvo)
        while self.proximo <= alvo:
            q = ler_rgb(self.proc, self.pd)
            if q is None:
                break
            self.atual, self.proximo = q, self.proximo + 1
        if self.atual is None:
            raise ErroDeMontagem(f"mapa pronto da cena: {self.arq.name} nao tem quadro em {alvo / self.pd.quadro.fps:.2f} s")
        return self.atual

    def fechar(self):
        if self.proc is not None:
            somar("mapa pronto", cpu_do_processo(getattr(self.proc, "pid", None)))
            fechar_rgb(self.proc)
            self.proc = None
