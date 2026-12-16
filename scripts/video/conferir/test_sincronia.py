import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import altura, ouvir, sincronia
    from scripts.video.conferir.base import Relatorio


@exige_numpy
class Som(unittest.TestCase):
    def test_correlacao_acha_o_atraso_em_ms(self):
        import numpy as np

        rng = np.random.default_rng(3)
        base = rng.standard_normal(2000)
        b = np.concatenate([np.zeros(300), base, np.zeros(400)])
        for atraso in (0, 12, -9):
            a = b[300 + atraso:300 + atraso + 1000]
            lag, corr = sincronia.correlacao_do_som(a, b, 40)
            self.assertAlmostEqual(lag, atraso, delta=0.6)
            self.assertGreater(corr, 0.95)

    def test_envelope_tem_piso_e_um_ponto_por_ms(self):
        import numpy as np

        e = sincronia.envelope(np.zeros(4800, dtype=np.float32))
        self.assertTrue((e == -34.0).all())
        self.assertEqual(len(e), (4800 - 240 + 47) // 48)

    def test_sem_lista_de_cortes_nao_mede(self):
        c = SimpleNamespace(parte=None, rel=Relatorio())
        sincronia.conferir_sincronia(c)
        self.assertEqual(c.rel.itens[0]["estado"], "sem medida")

    def test_diferenca_acima_de_40_ms_reprova(self):
        c = SimpleNamespace(parte=object(), rel=Relatorio())
        medidas = [{"t": 10.0, "trecho": 3, "som": 55.0, "corr": 0.9, "imagem": 5.0}, {"t": 20.0, "trecho": 4, "som": 8.0, "corr": 0.9, "imagem": 2.0}]
        with mock.patch.object(sincronia, "medir_pecas", return_value=medidas):
            sincronia.conferir_sincronia(c)
        self.assertEqual(c.rel.itens[0]["estado"], "falha")
        self.assertEqual(len(c.rel.itens[0]["detalhes"]), 1)


@exige_numpy
class Velocidade(unittest.TestCase):
    def conferir(self, ppm, real):
        c = SimpleNamespace(parte=object(), rel=Relatorio(), duracao=lambda: 100.0)
        with mock.patch.object(altura, "plano", return_value=([], real * 100.0)):
            altura.conferir_velocidade(c, ppm)
        return c.rel.itens[0]

    def test_dentro_do_teto_passa(self):
        self.assertEqual(self.conferir(160, 1.09)["estado"], "ok")

    def test_sem_lista_de_cortes_vale_so_o_ppm(self):
        c = SimpleNamespace(parte=None, rel=Relatorio(), duracao=lambda: 100.0)
        altura.conferir_velocidade(c, 177)
        self.assertEqual(c.rel.itens[0]["estado"], "falha")
        self.assertIn("177", c.rel.itens[0]["detalhes"][0])

    def test_ppm_ou_velocidade_acima_reprova(self):
        self.assertEqual(self.conferir(170, 1.09)["estado"], "falha")
        self.assertEqual(self.conferir(150, 1.2)["estado"], "falha")


@exige_numpy
class Ouvido(unittest.TestCase):
    def test_le_o_cache_sem_transcrever(self):
        with tempfile.TemporaryDirectory() as pasta:
            cache = os.path.join(pasta, "o.json")
            with open(cache, "w", encoding="utf-8") as arquivo:
                json.dump({"ditas": 1, "palavras": [], "erro_acustico": None, "frases": []}, arquivo)
            with mock.patch.object(ouvir, "ouvir_o_video", side_effect=AssertionError):
                self.assertEqual(ouvir.ouvido("v.mp4", (), 2, cache)["ditas"], 1)

    def test_sem_cache_transcreve_e_guarda(self):
        with tempfile.TemporaryDirectory() as pasta:
            cache = os.path.join(pasta, "n", "o.json")
            feito = {"ditas": 2, "palavras": [], "erro_acustico": None, "frases": []}
            with mock.patch.object(ouvir, "ouvir_o_video", return_value=feito):
                self.assertEqual(ouvir.ouvido("v.mp4", (), 2, cache), feito)
            self.assertTrue(os.path.isfile(cache))
