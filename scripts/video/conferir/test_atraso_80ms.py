import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import sincronia
    from scripts.video.conferir.base import Relatorio


@exige_numpy
class AtrasoPlantado(unittest.TestCase):
    def test_som_80_ms_atrasado_e_medido_em_80_ms(self):
        import numpy as np

        rng = np.random.default_rng(11)
        base = rng.standard_normal(3000)
        b = np.concatenate([np.zeros(300), base, np.zeros(400)])
        a = b[300 - 80:300 - 80 + 1500]
        lag, corr = sincronia.correlacao_do_som(a, b, 200)
        self.assertAlmostEqual(lag, -80, delta=0.6)
        self.assertGreater(corr, 0.95)

    def test_peca_com_som_80_ms_fora_da_imagem_reprova(self):
        sonda = {"streams": [{"codec_type": "video", "start_time": "0.0"}, {"codec_type": "audio", "start_time": "0.0"}]}
        c = SimpleNamespace(parte=object(), rel=Relatorio(), sonda=lambda: sonda)
        medida = [{"t": 12.0, "trecho": 5, "som": 80.0, "corr": 0.95, "imagem": 0.0}]
        with mock.patch.object(sincronia, "medir_pecas", return_value=medida):
            sincronia.conferir_sincronia(c)
        self.assertEqual(c.rel.itens[1]["estado"], "falha")
        self.assertIn("+80.0 ms", c.rel.itens[1]["detalhes"][0])


if __name__ == "__main__":
    unittest.main()
