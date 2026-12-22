import unittest
import unittest.mock
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy

CAIXA = [20, 20, 220, 220]


def _m(**mudar):
    m = SimpleNamespace(silhueta_limiar=5, silhueta_fecho=14, silhueta_minima=0.05, silhueta_salto=0.35, pena=2.0)
    for k, v in mudar.items():
        setattr(m, k, v)
    return m


def _quadro(com_dono=True, furo=False):
    import numpy as np
    rec = np.full((260, 260, 3), 11, np.uint8)
    if com_dono:
        rec[80:220, 70:170] = 120
        if furo:
            rec[140:160, 100:120] = 11
    return rec


@exige_numpy
class SilhuetaDoDono(unittest.TestCase):
    def test_dentro_da_silhueta_vale_a_camera_e_fora_dela_o_mapa(self):
        from scripts.video.montar import dono
        masc, _ = dono.mascara_da_silhueta(_quadro(), CAIXA, _m(), None)
        import numpy as np
        a = np.asarray(masc)
        self.assertGreater(a[150, 120], 250)
        self.assertEqual(int(a[30:60, 30:60].max()), 0)
        self.assertEqual(int(a[230:, :].max()), 0)

    def test_buraco_dentro_do_dono_e_preenchido(self):
        from scripts.video.montar import dono
        import numpy as np
        masc, _ = dono.mascara_da_silhueta(_quadro(furo=True), CAIXA, _m(), None)
        self.assertGreater(np.asarray(masc)[150, 110], 250)

    def test_quadro_sem_silhueta_usa_a_do_quadro_anterior(self):
        from scripts.video.montar import dono
        import numpy as np
        _, ultima = dono.mascara_da_silhueta(_quadro(), CAIXA, _m(), None)
        masc, usada = dono.mascara_da_silhueta(_quadro(com_dono=False), CAIXA, _m(), ultima)
        self.assertIs(usada, ultima)
        self.assertGreater(np.asarray(masc)[150, 120], 250)

    def test_sem_silhueta_e_sem_anterior_nao_cobre_nada(self):
        from scripts.video.montar import dono
        import numpy as np
        masc, usada = dono.mascara_da_silhueta(_quadro(com_dono=False), CAIXA, _m(), None)
        self.assertIsNone(usada)
        self.assertEqual(int(np.asarray(masc).max()), 0)

    def test_folga_de_cima_sobe_a_caixa_sem_passar_do_quadro(self):
        from scripts.video.montar import dono
        m = _m(silhueta_folga_cima=40, silhueta_folga_lado=0)
        self.assertEqual(dono.caixa_da_silhueta([100, 300, 500, 1000], m, 640), [100, 260, 500, 1000])
        self.assertEqual(dono.caixa_da_silhueta([100, 10, 500, 1000], m, 640), [100, 0, 500, 1000])

    def test_folga_de_lado_alarga_a_caixa_sem_sair_do_quadro(self):
        from scripts.video.montar import dono
        m = _m(silhueta_folga_cima=0, silhueta_folga_lado=100)
        self.assertEqual(dono.caixa_da_silhueta([150, 300, 500, 1000], m, 640), [50, 300, 600, 1000])
        self.assertEqual(dono.caixa_da_silhueta([30, 300, 560, 1000], m, 640), [0, 300, 640, 1000])

    def test_mutante_sem_fechar_buracos_o_furo_aparece(self):
        from scripts.video.montar import dono
        import numpy as np
        with unittest.mock.patch.object(dono.ndimage, "binary_fill_holes", side_effect=lambda x: x), \
                unittest.mock.patch.object(dono.ndimage, "binary_closing", side_effect=lambda x, iterations=1: x):
            masc, _ = dono.mascara_da_silhueta(_quadro(furo=True), CAIXA, _m(), None)
        self.assertEqual(int(np.asarray(masc)[150, 110]), 0)


if __name__ == "__main__":
    unittest.main()
