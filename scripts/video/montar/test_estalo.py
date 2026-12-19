import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy

ESTALO = [-120] * 9 + [-52, -29, -31, -38, -44, -49, -54, -58, -57, -57, -60, -61, -63, -52, -36] + [-14] * 40
FALA = [-120] * 9 + [-40, -20] + [-14] * 50


def _palavra(s, e):
    return {"s": s, "e": e, "w": "Before"}


@exige_numpy
class EstaloAntesDaFala(unittest.TestCase):
    def test_estalo_curto_e_vale_marcam_o_comeco_da_fala(self):
        from scripts.video.montar.estalo import vale

        v = vale(ESTALO, 0.09, -30.0)
        self.assertIsNotNone(v)
        self.assertAlmostEqual(v[1], 0.24)
        self.assertTrue(0.12 <= v[0] < 0.24)

    def test_fala_direta_nao_tem_estalo(self):
        from scripts.video.montar.estalo import vale

        self.assertIsNone(vale(FALA, 0.09, -30.0))

    def test_vale_raso_nao_e_estalo(self):
        from scripts.video.montar.estalo import vale

        raso = [-120] * 9 + [-29, -31, -33, -35, -36, -36, -35, -34] + [-14] * 40
        self.assertIsNone(vale(raso, 0.09, -30.0))

    def test_estalo_no_comeco_da_palavra_curta_e_a_palavra(self):
        from scripts.video.montar.estalo import vale

        self.assertIsNone(vale(ESTALO, 0.09, -30.0, _palavra(0.09, 0.40)))
        self.assertIsNotNone(vale(ESTALO, 0.09, -30.0, _palavra(0.0, 0.80)))

    def test_palavra_que_acaba_antes_da_fala_nao_deixa_cortar(self):
        from scripts.video.montar.estalo import vale

        self.assertIsNone(vale(ESTALO, 0.09, -30.0, _palavra(-0.5, 0.20)))

    def test_medida_comeca_depois_do_estalo_e_pede_tom_de_sala(self):
        import numpy as np
        from scripts.video.montar.medida import medir_trecho

        db = np.array([-120.0] * 100 + ESTALO + [-120.0] * 100)
        t = {"inicio": 1.0, "fim": 1.7, "fala_fim": None, "recorte": None, "inicio_fixo": False}
        m = medir_trecho(db, -44.0, t, [_palavra(1.0, 1.65)])
        self.assertAlmostEqual(m["ini_som"], 1.24)
        self.assertAlmostEqual(m["som_antes"], 1.24)

    def test_pausa_que_acaba_num_estalo_vai_ate_a_fala(self):
        import numpy as np
        from scripts.video.montar.corte_pausa import silencios

        db = np.array([-14.0] * 60 + [-120.0] * 60 + ESTALO[9:] + [-120.0] * 20)
        f = SimpleNamespace(db=db, limiar=-44.0, palavras=[_palavra(1.0, 1.8)])
        rt = SimpleNamespace(janela_rms=0.03, silencio_abaixo_da_fala=25.0, pausa_longa=0.26)
        q = silencios(f, (0.0, 2.0), rt)
        self.assertEqual(len(q), 1)
        self.assertAlmostEqual(q[0][1], 1.35)


if __name__ == "__main__":
    unittest.main()
