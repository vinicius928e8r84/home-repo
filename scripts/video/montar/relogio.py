import bisect

from scripts.video.montar.base import ErroDeMontagem

MINIMA, MAXIMA = 0.5, 2.0


def velocidade_do_trecho(t, numero, padrao):
    v = float(t.get("velocidade", padrao))
    if not MINIMA <= v <= MAXIMA:
        raise ErroDeMontagem(f"trecho {numero}: velocidade {v} fora do que o montar aceita ({MINIMA} a {MAXIMA})")
    return v


class Relogio:
    def __init__(self, pedacos):
        self.t, self.v, self.s = [], [], []
        for t, v in pedacos:
            if self.v and abs(self.v[-1] - v) < 1e-9:
                continue
            if self.t:
                self.s.append(self.s[-1] + (t - self.t[-1]) / self.v[-1])
            else:
                self.s.append(0.0)
            self.t.append(float(t))
            self.v.append(float(v))

    def _na_linha(self, t):
        return max(0, bisect.bisect_right(self.t, t + 1e-9) - 1)

    def saida(self, t):
        i = self._na_linha(t)
        return self.s[i] + (t - self.t[i]) / self.v[i]

    def linha(self, s):
        i = max(0, bisect.bisect_right(self.s, s + 1e-9) - 1)
        return self.t[i] + (s - self.s[i]) * self.v[i]

    def dura(self, a, b):
        return self.saida(b) - self.saida(a)

    def depois(self, t, segundos):
        return self.linha(self.saida(t) + segundos)

    def vel(self, t):
        return self.v[self._na_linha(t)]

    def mudancas(self):
        return list(zip(self.t, self.v))

    def expressao(self, variavel):
        partes = [f"({variavel})/{self.v[0]:.6f}"]
        for i in range(1, len(self.t)):
            passo = 1.0 / self.v[i] - 1.0 / self.v[i - 1]
            partes.append(f"max(0,({variavel})-{self.t[i]:.6f})*({passo:.9f})")
        return "+".join(partes)


def uniforme(vel):
    return Relogio([(0.0, vel)])


def do_plano(P, segs):
    return Relogio([(s["t"], P.trechos[s["k"]]["vel"]) for s in segs])
