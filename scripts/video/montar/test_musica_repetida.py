import unittest

from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class MusicaCurtaRepete(unittest.TestCase):
    def test_faixa_mais_curta_que_o_video_nao_deixa_silencio(self):
        import numpy as np
        from scripts.video.montar.audio import repetir

        x = np.ones((1000, 2), dtype=np.float32)
        y = repetir(x, 5300, 100, fusao=2.0)
        self.assertEqual(y.shape, (5300, 2))
        self.assertGreater(float(np.abs(y).min()), 0.5)

    def test_faixa_maior_que_o_video_so_corta(self):
        import numpy as np
        from scripts.video.montar.audio import repetir

        x = np.arange(100, dtype=np.float32).reshape(-1, 1)
        self.assertEqual(repetir(x, 40, 10).shape, (40, 1))
        self.assertEqual(float(repetir(x, 40, 10)[39, 0]), 39.0)

    def test_emenda_e_continua_sem_salto(self):
        import numpy as np
        from scripts.video.montar.audio import repetir

        t = np.arange(2000) / 100
        x = np.sin(2 * np.pi * t)[:, None].astype(np.float32)
        y = repetir(x, 7000, 100, fusao=2.0)
        self.assertLess(float(np.abs(np.diff(y[:, 0])).max()), 0.2)


@exige_numpy
class PapelDaTroca(unittest.TestCase):
    def test_papel_e_ruido_curto_normalizado_e_sem_clique(self):
        import numpy as np
        from scripts.video.montar.audio import gerar_papel

        p = gerar_papel(48000)
        self.assertEqual(p.shape, (int(0.26 * 48000), 2))
        self.assertAlmostEqual(float(np.abs(p).max()), 1.0, places=5)
        self.assertLess(abs(float(p[0, 0])), 0.05)
        self.assertLess(abs(float(p[-1, 0])), 0.05)

    def test_o_padrao_troca_o_whoosh_pelo_papel(self):
        from scripts.video.montar import padrao

        self.assertEqual(padrao.carregar().som.efeito_de_cena, "papel")
