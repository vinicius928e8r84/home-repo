import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class JanelaDeQuadros(unittest.TestCase):
    def setUp(self):
        import numpy as np

        from scripts.video.conferir import sincronia

        self.np, self.sincronia = np, sincronia

    def falso(self, ini, n):
        ids = list(range(round(ini * 30 + 0.4), round(ini * 30 + 0.4) + n))
        return ids, self.np.array([[[i]] for i in ids], self.np.float32)

    def test_a_janela_entrega_os_mesmos_quadros_que_cada_busca_sozinha(self):
        pedidos = [((100 - 0.5) / 30, 1), ((200 - 0.5) / 30, 1), ((150 - 4.5) / 30, 9)]
        with mock.patch.object(self.sincronia, "quadros", side_effect=lambda v, t, n: self.falso(t, n)) as busca:
            achados = self.sincronia.quadros_dos_pedidos("v.mp4", pedidos)
        self.assertEqual(busca.call_count, 1)
        self.assertEqual([ids for ids, _ in achados], [[100], [200], list(range(146, 155))])
        self.assertEqual([int(q[0, 0]) for q in achados[0][1]], [100])

    def test_vao_grande_demais_volta_a_uma_busca_por_pedido(self):
        pedidos = [(1.0, 1), (60.0, 1)]
        with mock.patch.object(self.sincronia, "quadros", side_effect=lambda v, t, n: self.falso(t, n)) as busca:
            achados = self.sincronia.quadros_dos_pedidos("v.mp4", pedidos)
        self.assertEqual(busca.call_count, 2)
        self.assertEqual(len(achados), 2)


if __name__ == "__main__":
    unittest.main()
