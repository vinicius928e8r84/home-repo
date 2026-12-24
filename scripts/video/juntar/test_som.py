import tempfile
import unittest
from pathlib import Path

from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class MusicaEmBlocos(unittest.TestCase):
    def test_mutante_musica_lida_em_blocos_e_igual_a_inteira(self):
        import numpy as np
        from scripts.video.juntar import som
        from scripts.video.montar.audio import gravar_wav, ler_wav, repetir

        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "m.wav"
            ruido = np.random.default_rng(3).uniform(-0.5, 0.5, (3 * som.SR, 2))
            ruido[-som.SR // 2:] = 0
            gravar_wav(arquivo, ruido, som.SR)
            base = ler_wav(arquivo)[:-som.SR // 2]
            for total, adianta in ((2 * som.SR, 0), (9 * som.SR + 7, 0), (5 * som.SR, 3 * som.SR)):
                with self.subTest(total=total, adianta=adianta), som.Musica(arquivo, total + adianta) as musica:
                    pedacos = [musica.pega(adianta + i, min(50001, total - i)) for i in range(0, total, 50001)]
                    esperado = repetir(base, total + adianta, som.SR, som.FUSAO_S)[adianta:]
                    self.assertLess(float(np.abs(np.concatenate(pedacos) - esperado).max()), 1e-6)

    def test_musica_muda_e_recusada(self):
        import numpy as np
        from scripts.video.juntar import som
        from scripts.video.montar.audio import gravar_wav

        with tempfile.TemporaryDirectory() as pasta:
            gravar_wav(Path(pasta) / "m.wav", np.zeros((som.SR, 2)), som.SR)
            with self.assertRaisesRegex(ValueError, "vazia"):
                som.Musica(Path(pasta) / "m.wav", som.SR)
