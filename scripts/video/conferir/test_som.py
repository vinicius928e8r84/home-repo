import unittest

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import som


@exige_numpy
class Estalos(unittest.TestCase):
    def ruido(self, n=48000):
        import numpy as np

        return (np.random.default_rng(1).standard_normal(n) * 0.02).astype(np.float32)

    def test_ruido_limpo_nao_tem_estalo(self):
        x = self.ruido()
        amp, razao = som.estalos(x, 23000, 25000)
        self.assertLess(razao, 12)

    def test_degrau_na_emenda_e_estalo(self):
        x = self.ruido()
        x[24000:] += 0.6
        amp, razao = som.estalos(x, 23900, 24100)
        self.assertGreater(amp, 0.4)
        self.assertGreater(razao, 12)

    def test_pico_de_amostra(self):
        import numpy as np

        x = np.zeros((100, 2), dtype=np.float32)
        x[3, 1] = 0.5
        self.assertAlmostEqual(som.pico_amostra(x), -6.02, places=1)
