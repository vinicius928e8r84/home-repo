import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import bordas
    from scripts.video.conferir.base import Relatorio


def db_com_fala(trechos, n=2000):
    import numpy as np

    db = np.full(n, -60.0)
    for a, b in trechos:
        db[int(a / 0.005):int(b / 0.005)] = -15.0
    return db


@exige_numpy
class Folgas(unittest.TestCase):
    def test_quieto_ao_redor_mede_o_silencio_dos_dois_lados(self):
        fala = db_com_fala([(1.0, 2.0), (3.0, 4.0)]) > -30
        antes, depois = bordas.quieto_ao_redor(fala, 2.5)
        self.assertAlmostEqual(antes, 0.5, delta=0.011)
        self.assertAlmostEqual(depois, 0.5, delta=0.011)
        self.assertEqual(bordas.quieto_ao_redor(fala, 1.5), (0.0, 0.0))

    def conferencia(self, trecho, fala):
        parte = SimpleNamespace(pd=SimpleNamespace(ritmo=SimpleNamespace(pre=0.15, folga=0.30)))
        c = SimpleNamespace(parte=parte, rel=Relatorio(), db=lambda: db_com_fala(fala))
        with mock.patch.object(bordas, "trechos_no_video", return_value=[trecho]), mock.patch.object(bordas, "trocas_de_cena", return_value=[]):
            bordas.conferir_bordas(c)
        return c.rel

    def trecho(self, t0, t1, emenda="."):
        return {"num": 1, "cena": 1, "t0": t0, "t1": t1, "emenda": emenda, "internos": []}

    def test_folgas_certas_passam(self):
        rel = self.conferencia(self.trecho(1.0, 3.0), [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual([i["estado"] for i in rel.itens], ["ok", "ok"])

    def test_fim_com_menos_de_30_cs_reprova_e_comeco_curto_avisa(self):
        rel = self.conferencia(self.trecho(1.0, 3.0), [(1.05, 2.9), (3.1, 4.0)])
        self.assertEqual([i["estado"] for i in rel.itens], ["falha", "aviso"])

    def test_virgula_nao_exige_folga_no_fim(self):
        rel = self.conferencia(self.trecho(1.0, 3.0, ","), [(1.2, 2.95), (3.0, 4.0)])
        self.assertEqual(rel.itens[0]["estado"], "ok")
