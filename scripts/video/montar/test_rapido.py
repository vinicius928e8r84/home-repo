import unittest

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar import test_mapa as base
from scripts.video.montar.test_mapa import FUNDO, _mapa, _pd, _por_cursor


@exige_numpy
class FundoRapido(unittest.TestCase):
    def test_mutante_o_caminho_rapido_troca_os_mesmos_pixels_que_a_conta_por_canal(self):
        import numpy as np
        from scripts.video.montar.fundo import no_fundo
        sorte = np.random.default_rng(3)
        for fundo, folga in ((FUNDO, 6), ([250, 3, 128], 9), ([0, 255, 40], 0)):
            a = np.clip(np.asarray(fundo) + sorte.integers(-14, 15, (40, 50, 3)), 0, 255).astype(np.uint8)
            perto = (np.abs(a.astype(int) - fundo) <= folga).all(axis=2)
            esperado = a.copy()
            esperado[perto] = fundo
            self.assertEqual(no_fundo(a, fundo, folga).tolist(), esperado.tolist())
            self.assertGreater(int(perto.sum()), 0)
            self.assertGreater(int((~perto).sum()), 0)



@exige_numpy
class CursorRapido(unittest.TestCase):
    def test_mutante_a_busca_rapida_acha_o_mesmo_que_contar_voto_por_pixel(self):
        import numpy as np
        from scripts.video.montar.cursor import achar_cursor, molde
        cur = _pd().mapa.cursor
        claro, escuro = molde(cur.forma)
        h, w = claro.shape

        def contando(img):
            b = (img >= cur.claro).all(axis=2)
            achados = []
            for y in range(img.shape[0] - h + 1):
                for x in range(img.shape[1] - w + 1):
                    janela = b[y:y + h, x:x + w]
                    if (janela & claro).sum() >= cur.acerto * claro.sum() and (janela & escuro).sum() <= cur.engano * escuro.sum():
                        achados.append([x, y, x + w, y + h])
            return achados

        sorte = np.random.default_rng(7)
        for _ in range(6):
            img = _mapa(60, 80)
            for _ in range(3):
                _por_cursor(img, int(sorte.integers(0, 80 - w)), int(sorte.integers(0, 60 - h)), cur.forma)
            ruido = sorte.random(img.shape[:2]) < 0.04
            img[ruido] = 255
            img[:, -3:] = 255
            self.assertEqual(achar_cursor(img, cur), contando(img))
        self.assertEqual(len(achar_cursor(_por_cursor(_mapa(h, w), 0, 0, cur.forma), cur)), 1)



@exige_numpy
class MapaProntoComSalto(unittest.TestCase):
    MAPA = base.MapaProntoDaCena.MAPA

    def test_mutante_salto_maior_que_um_segundo_reabre_no_quadro_em_vez_de_ler_tudo_no_meio(self):
        pronto, aberturas = base.MapaProntoDaCena._pronto(self, 160)
        self.assertEqual(int(pronto.quadro(100.0)[0, 0, 0]), 0)
        self.assertEqual(int(pronto.quadro(101.0)[0, 0, 0]), 30)
        self.assertEqual(len(aberturas), 1)
        self.assertEqual(int(pronto.quadro(111.09)[0, 0, 0]), 88)
        self.assertEqual(len(aberturas), 2)
        self.assertAlmostEqual(aberturas[-1], 87.75 / 30)
