import unittest

from scripts.video.mapa import desenho
from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.mapa import travas_quadro

BRANCO = (242, 242, 242)
MAPA = ((250, 90, 20, 20), (1130, 760, 20, 20))


def quadro(nivel=12, blocos=MAPA):
    pixels = np.full((1080, 1920, 3), nivel, np.uint8)
    for bloco in blocos:
        pintar(pixels, bloco, BRANCO)
    return pixels


def pintar(pixels, bloco, cor):
    x, y, w, h = bloco
    pixels[y:y + h, x:x + w] = cor
    return pixels


@exige_numpy
class MutantesDoQuadro(unittest.TestCase):
    def setUp(self):
        self.estilo = desenho.estilo()

    def achados(self, trava, pixels):
        return travas_quadro.TRAVAS[trava](pixels, self.estilo)

    def um(self, achados, *trechos):
        self.assertEqual(len(achados), 1, achados)
        for trecho in trechos:
            self.assertIn(trecho, achados[0])

    def test_o_quadro_do_padrao_passa_em_todas(self):
        self.assertEqual(travas_quadro.conferir(quadro(), self.estilo), [])
        self.assertEqual(len(travas_quadro.TRAVAS), 4)
        pequeno = travas_quadro.conferir(np.full((720, 1280, 3), 12, np.uint8), self.estilo)
        self.um(pequeno, "quadro de 1280 x 720", "1920 x 1080")

    def test_mutante_fundo_diferente_do_fundo_do_motion(self):
        trava = "mapa-fundo-do-motion"
        for nivel in (10, 11, 12, 13, 14):
            self.assertEqual(self.achados(trava, quadro(nivel)), [], nivel)
        self.um(self.achados(trava, quadro(16)), "fundo (16, 16, 16)", "(12, 12, 12)")
        self.um(self.achados(trava, quadro(15)), "fundo (15, 15, 15)")
        self.um(self.achados(trava, quadro(9)), "fundo (9, 9, 9)")
        azulado = quadro()
        azulado[..., 2] = 20
        self.um(self.achados(trava, azulado), "fundo (12, 12, 20)")
        cheio = quadro(blocos=((250, 90, 1000, 400),))
        self.assertEqual(self.achados(trava, cheio), [])
        so_no_canto = pintar(pintar(quadro(), (1168, 698, 752, 382), (16, 16, 16)), (500, 935, 730, 90), (16, 16, 16))
        self.assertEqual(self.achados(trava, so_no_canto), [])

    def test_mutante_borda_de_outra_cor_em_cada_lado(self):
        trava = "fundo-de-borda-a-borda"
        self.assertEqual(self.achados(trava, quadro()), [])
        self.assertEqual(self.achados(trava, quadro(16)), [])
        faixas = {"de cima": (200, 0, 600, 24), "de baixo": (200, 1056, 600, 24), "esquerda": (0, 200, 24, 600), "direita": (1896, 30, 24, 600)}
        for lado, faixa in faixas.items():
            with self.subTest(lado=lado):
                self.um(self.achados(trava, pintar(quadro(), faixa, (30, 30, 30))), f"borda {lado}", "com outra cor")
                self.um(self.achados(trava, pintar(quadro(), faixa, (15, 15, 15))), f"borda {lado}")
                self.assertEqual(self.achados(trava, pintar(quadro(), faixa, (14, 14, 14))), [])
        inteira = self.achados(trava, pintar(quadro(), (0, 0, 30, 1080), (30, 30, 30)))
        self.assertEqual(len(inteira), 3, inteira)
        self.um(self.achados(trava, pintar(quadro(), (0, 200, 1, 600), (30, 30, 30))), "borda esquerda", "2.3%")
        self.um(self.achados(trava, pintar(quadro(), (0, 500, 100, 50), BRANCO)), "borda esquerda")
        self.assertEqual(self.achados(trava, pintar(quadro(), (24, 500, 100, 50), BRANCO)), [])
        self.assertEqual(self.achados(trava, pintar(quadro(), (0, 500, 5, 5), BRANCO)), [])
        self.um(self.achados(trava, pintar(quadro(), (0, 500, 8, 8), BRANCO)), "borda esquerda", "0.2%")
        camera = pintar(pintar(quadro(), (1896, 700, 24, 380), BRANCO), (1300, 1056, 620, 24), BRANCO)
        self.assertEqual(self.achados(trava, camera), [])
        self.um(self.achados(trava, pintar(quadro(), (200, 0, 600, 1), (30, 30, 30))), "borda de cima: 1.3%")
        cantos = {(0, 0, 46, 24): ("borda de cima: 2.4%", "borda esquerda: 2.2%"), (0, 1056, 30, 24): ("borda de baixo: 2.6%", "borda esquerda: 2.2%"),
                  (1874, 0, 46, 24): ("borda de cima: 2.4%", "borda direita: 3.4%")}
        for canto, esperado in cantos.items():
            with self.subTest(canto=canto):
                vistos = self.achados(trava, pintar(quadro(), canto, (30, 30, 30)))
                self.assertEqual([achado.split(" com outra cor")[0] for achado in vistos], list(esperado))
        no_limite = dict(self.estilo, fundo=dict(self.estilo["fundo"], borda_fora=64 / (24 * 1080)))
        self.assertEqual(travas_quadro.borda_a_borda(pintar(quadro(), (0, 500, 8, 8), BRANCO), no_limite), [])

    def test_mutante_mapa_pequeno_no_quadro(self):
        trava = "mapa-ocupacao-minima"
        livre = float(travas_quadro.livre(self.estilo, (1080, 1920)).sum())
        self.assertEqual(livre, 1920 * 1080 - 752 * 382 - 668 * 90)

        def mapa(largo, alto):
            return quadro(blocos=((250, 90, 20, 20), (250 + largo - 20, 90 + alto - 20, 20, 20)))

        self.assertEqual(self.achados(trava, mapa(900, 700)), [])
        self.assertAlmostEqual(travas_quadro.ocupacao(mapa(900, 700), self.estilo), 630000 / livre, places=6)
        self.assertEqual(self.achados(trava, mapa(900, 672)), [])
        self.um(self.achados(trava, mapa(900, 671)), "o mapa ocupa 35% da área livre", "o mínimo é 35%")
        self.um(self.achados(trava, mapa(900, 560)), "o mapa ocupa 29%")
        self.um(self.achados(trava, quadro(blocos=())), "o mapa ocupa 0%")
        apagado = pintar(mapa(900, 560), (250, 800, 900, 20), (50, 50, 50))
        self.um(self.achados(trava, apagado), "o mapa ocupa 29%")
        self.um(self.achados(trava, pintar(mapa(900, 560), (250, 800, 900, 20), (52, 52, 52))), "o mapa ocupa 29%")
        self.assertEqual(self.achados(trava, pintar(mapa(900, 560), (250, 800, 900, 20), (53, 53, 53))), [])
        no_limite = dict(self.estilo, minimos=dict(self.estilo["minimos"], ocupacao=travas_quadro.ocupacao(mapa(900, 700), self.estilo)))
        self.assertEqual(travas_quadro.ocupacao_minima(mapa(900, 700), no_limite), [])
        na_camera = pintar(pintar(mapa(900, 560), (1500, 1000, 100, 50), BRANCO), (600, 950, 100, 50), BRANCO)
        self.um(self.achados(trava, na_camera), "o mapa ocupa 29%")

    def test_mutante_peca_embaixo_da_camera(self):
        trava = "canto-da-camera-livre"
        self.assertEqual(self.achados(trava, quadro()), [])
        dentro = {(1168, 698, 100, 40): "(1168, 698)", (1500, 900, 40, 40): "(1500, 900)", (1819, 1039, 101, 41): "(1819, 1039)"}
        for bloco, onde in dentro.items():
            with self.subTest(dentro=bloco):
                self.um(self.achados(trava, pintar(quadro(), bloco, BRANCO)), "px do mapa embaixo da câmera", onde)
        for bloco in ((1068, 698, 100, 100), (1168, 658, 400, 40), (1068, 598, 100, 100)):
            with self.subTest(fora=bloco):
                self.assertEqual(self.achados(trava, pintar(quadro(), bloco, BRANCO)), [])
        self.um(self.achados(trava, pintar(quadro(), (1067, 698, 102, 100), BRANCO)), "100 px do mapa", "(1168, 698)")
        self.um(self.achados(trava, pintar(quadro(), (1168, 697, 100, 2), BRANCO)), "100 px do mapa", "(1168, 698)")
        self.um(self.achados(trava, pintar(quadro(), (1600, 800, 1, 1), BRANCO)), "1 px do mapa")
        self.um(self.achados(trava, pintar(quadro(), (1600, 800, 10, 10), (53, 53, 53))), "100 px do mapa")
        self.assertEqual(self.achados(trava, pintar(quadro(), (1600, 800, 10, 10), (52, 52, 52))), [])
        x0, y0, x1, y1 = self.estilo["marca_dagua_do_tldraw"]
        self.assertEqual(self.estilo["marca_dagua_do_tldraw"], [1816, 1040, 1916, 1076])
        self.assertEqual(self.achados(trava, pintar(quadro(), (x0, y0, x1 - x0, y1 - y0), BRANCO)), [])
        self.assertEqual(self.achados(trava, pintar(quadro(), (x0, y0, 1, 1), BRANCO)), [])
        self.assertEqual(self.achados(trava, pintar(quadro(), (x1 - 1, y1 - 1, 1, 1), BRANCO)), [])
        for bloco, onde in (((x0 - 1, 1050, 1, 1), "(1815, 1050)"), ((x1, 1050, 1, 1), "(1916, 1050)"),
                            ((1850, y0 - 1, 1, 1), "(1850, 1039)"), ((1850, y1, 1, 1), "(1850, 1076)")):
            with self.subTest(colado_na_marca=bloco):
                self.um(self.achados(trava, pintar(quadro(), bloco, BRANCO)), "1 px do mapa", onde)
        for peca, onde in (((1600, 800, 10, 10), "(1600, 800)"), ((x0 - 10, y0, 10, 10), "(1806, 1040)")):
            with self.subTest(peca_com_a_marca=peca):
                com_marca = pintar(pintar(quadro(), (x0, y0, x1 - x0, y1 - y0), BRANCO), peca, BRANCO)
                self.um(self.achados(trava, com_marca), "100 px do mapa", onde)

    def test_mutante_peca_apagada_antes_do_passo(self):
        escondidas = [("'Brakes'", (250, 592, 218, 88)), ("'checks'", (270.4, 791.4, 87, 35))]

        def achados(pixels):
            return travas_quadro.fantasma(pixels, escondidas, self.estilo)

        self.assertEqual(achados(quadro()), [])
        self.um(achados(pintar(quadro(), (260, 600, 150, 40), (40, 40, 40))), "'Brakes': 6000 px aparecem antes do passo da peça")
        self.um(achados(pintar(quadro(), (260, 600, 150, 40), BRANCO)), "'Brakes'")
        self.um(achados(pintar(quadro(), (280, 800, 30, 10), (40, 40, 40))), "'checks': 300 px")
        self.assertEqual(len(achados(pintar(quadro(), (260, 600, 150, 240), (40, 40, 40)))), 2)
        self.um(achados(pintar(quadro(), (260, 600, 150, 40), (19, 19, 19))), "'Brakes'")
        self.assertEqual(achados(pintar(quadro(), (260, 600, 150, 40), (18, 18, 18))), [])
        self.assertEqual(achados(pintar(quadro(), (260, 600, 4, 3), (40, 40, 40))), [])
        self.um(achados(pintar(quadro(), (260, 600, 13, 1), (40, 40, 40))), "'Brakes': 13 px")
        self.assertEqual(achados(pintar(quadro(), (260, 300, 150, 40), (40, 40, 40))), [])
        self.assertEqual(achados(pintar(quadro(), (470, 592, 150, 88), (40, 40, 40))), [])
        self.um(travas_quadro.conferir(pintar(quadro(), (260, 600, 150, 40), (40, 40, 40)), self.estilo, escondidas), "mapa-sem-fantasma: 'Brakes'")
        no_canto = pintar(quadro(), (0, 0, 50, 50), (40, 40, 40))
        self.um(travas_quadro.fantasma(no_canto, [("'fora'", (-10, -10, 60, 60))], self.estilo), "'fora': 2500 px")
        pela_metade = quadro(blocos=((250, 90, 20, 20), (1230, 500, 20, 20)))
        self.um(travas_quadro.conferir(pela_metade, self.estilo), "mapa-ocupacao-minima")
        self.assertEqual(travas_quadro.conferir(pela_metade, self.estilo, escondidas), [])


if __name__ == "__main__":
    unittest.main()
