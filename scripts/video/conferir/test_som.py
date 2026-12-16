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


@exige_numpy
class Volume(unittest.TestCase):
    def conferir(self, lufs, pico):
        import numpy as np
        from types import SimpleNamespace
        from unittest import mock

        from scripts.video.conferir.base import Relatorio
        c = SimpleNamespace(video="v.mp4", rel=Relatorio(), estereo=lambda: np.zeros((10, 2), dtype=np.float32))
        with mock.patch.object(som, "loudness", return_value=(lufs, 5.0, pico)):
            som.conferir_volume(c)
        return [i["estado"] for i in c.rel.itens]

    def test_os_limites_do_dono_estao_no_arquivo(self):
        from scripts.video.conferir.base import LIMITES
        self.assertEqual((LIMITES["som"]["lufs"], LIMITES["som"]["tolerancia_lufs"], LIMITES["som"]["pico_dbfs"]), (-14.0, 1.0, -1.0))

    def test_menos_14_passa(self):
        self.assertEqual(self.conferir(-14.0, -3.0), ["ok", "ok"])

    def test_dentro_da_tolerancia_passa_nos_dois_lados(self):
        self.assertEqual(self.conferir(-13.2, -3.0)[0], "ok")
        self.assertEqual(self.conferir(-14.8, -3.0)[0], "ok")

    def test_fora_da_tolerancia_reprova_nos_dois_lados(self):
        self.assertEqual(self.conferir(-12.5, -3.0)[0], "falha")
        self.assertEqual(self.conferir(-15.5, -3.0)[0], "falha")

    def test_menos_16_reprova_mesmo_sendo_um_alvo_comum(self):
        self.assertEqual(self.conferir(-16.0, -3.0)[0], "falha")

    def test_pico_acima_de_menos_1_reprova_e_o_limite_exato_tambem(self):
        self.assertEqual(self.conferir(-14.0, 0.5)[1], "falha")
        self.assertEqual(self.conferir(-14.0, -1.0)[1], "falha")
        self.assertEqual(self.conferir(-14.0, -1.2)[1], "ok")


@exige_numpy
class Salto(unittest.TestCase):
    def conferir(self, niveis):
        from types import SimpleNamespace
        from unittest import mock

        from scripts.video.conferir.base import Relatorio
        c = SimpleNamespace(parte=object(), rel=Relatorio())
        with mock.patch.object(som, "nivel_por_trecho", return_value=[(i + 1, n) for i, n in enumerate(niveis)]):
            som.conferir_salto(c)
        return c.rel.itens[0]

    def test_trechos_com_o_mesmo_volume_passam(self):
        self.assertEqual(self.conferir([-20.0, -21.5, -20.5])["estado"], "ok")

    def test_salto_de_5_db_entre_vizinhos_reprova_e_diz_quais(self):
        item = self.conferir([-20.0, -20.5, -26.0])
        self.assertEqual(item["estado"], "falha")
        self.assertIn("do trecho 2 para o 3", item["detalhes"][0])

    def test_o_teto_e_o_do_dono_3_db(self):
        from scripts.video.conferir.base import LIMITES
        self.assertEqual(LIMITES["som"]["salto_db"], 3.0)
        self.assertEqual(self.conferir([-20.0, -23.5])["estado"], "falha")
