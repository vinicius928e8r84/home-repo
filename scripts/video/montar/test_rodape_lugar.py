import unittest

from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class RodapeForaDoTextoDoMapa(unittest.TestCase):
    def _mascara(self, ocupados):
        import numpy as np
        m = np.zeros((1080, 1920), dtype=bool)
        for x0, y0, x1, y1 in ocupados:
            m[y0:y1, x0:x1] = True
        return m

    def test_mutante_texto_do_mapa_no_lugar_fixo_manda_o_rodape_para_outro_canto(self):
        from scripts.video.montar import rodape_lugar
        mascara = self._mascara([(60, 740, 900, 900)])
        fixo = (70, 760)
        self.assertGreater(rodape_lugar.tinta_em(mascara, (fixo[0], fixo[1], fixo[0] + 700, fixo[1] + 140)), 0)
        pos, tinta = rodape_lugar.escolher(mascara, (700, 140), [fixo, (70, 60), (70, 410)], 16)
        self.assertNotEqual(pos, fixo)
        self.assertEqual(tinta, 0)

    def test_sem_texto_no_lugar_fixo_ele_fica_onde_estava(self):
        from scripts.video.montar import rodape_lugar
        pos, tinta = rodape_lugar.escolher(self._mascara([(60, 60, 900, 200)]), (700, 140), [(70, 760), (70, 60)], 16)
        self.assertEqual((pos, tinta), ((70, 760), 0))

    def test_tudo_ocupado_escolhe_o_menos_ocupado(self):
        from scripts.video.montar import rodape_lugar
        mascara = self._mascara([(0, 0, 1920, 1080)])
        mascara[700:900, 60:800] = False
        pos, _ = rodape_lugar.escolher(mascara, (700, 140), [(70, 60), (70, 760)], 16)
        self.assertEqual(pos, (70, 760))

    def test_tinta_e_o_que_difere_do_fundo(self):
        import numpy as np
        from scripts.video.montar import rodape_lugar
        q = np.full((4, 4, 3), 12, dtype=np.uint8)
        q[1, 1] = (242, 242, 242)
        self.assertEqual(int(rodape_lugar.tinta(q, (12, 12, 12)).sum()), 1)

    def test_o_padrao_traz_outros_lugares_alem_do_fixo(self):
        from scripts.video.montar.test_portadas import _padrao
        lugares = _padrao().etiqueta.lugares
        self.assertGreater(len(lugares), 1)
        self.assertEqual(list(lugares[0]), [70, 760])


if __name__ == "__main__":
    unittest.main()
