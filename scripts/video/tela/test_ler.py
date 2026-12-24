import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec("cv2") and importlib.util.find_spec("numpy"), "sem cv2 ou numpy")
class Ler(unittest.TestCase):
    def setUp(self):
        import numpy as np
        from scripts.video.tela import ler

        self.np, self.ler, self.vistas = np, ler, []

    def tela(self, *marcas):
        q = self.np.zeros((self.ler.ALTURA, self.ler.LARGURA, 3), self.np.uint8)
        for x, y, tom in marcas:
            q[y:y + 20, x:x + 100] = tom
        return q

    def leitor(self, recorte):
        self.vistas.append(recorte.shape[:2])
        achados = []
        for tom in (100, 200):
            ys, xs = self.np.where(recorte[..., 0] == tom)
            if len(ys):
                achados.append((f"texto {tom}", [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]))
        return achados

    def test_tela_parada_e_lida_uma_vez(self):
        linhas = self.ler.ler([self.tela((300, 300, 100))] * 5, self.leitor)
        self.assertEqual(len(self.vistas), 1)
        self.assertEqual([(a["de"], a["ate"], a["caixa"]) for a in linhas], [(0.0, 5.0, [300, 300, 400, 320])])

    def test_texto_novo_le_so_a_regiao_que_mudou_e_mantem_o_antigo(self):
        a, b = self.tela((300, 300, 100)), self.tela((300, 300, 100), (1500, 900, 200))
        linhas = self.ler.ler([a, b, b, a], self.leitor)
        self.assertLess(self.vistas[1][0] * self.vistas[1][1], self.ler.LARGURA * self.ler.ALTURA / 4)
        self.assertEqual([(x["texto"], x["de"], x["ate"]) for x in linhas], [("texto 100", 0.0, 4.0), ("texto 200", 0.0, 3.0)])
        self.assertEqual(linhas[1]["caixa"], [1500, 900, 1600, 920])
