import unittest

from scripts.test_crew_vigia import VigiaCase


class FirstmateDesativado(VigiaCase):
    def test_o_vigia_nao_consulta_mais_o_firstmate(self):
        chamadas = []
        self.crew.module("time_firstmate").ler_recibos = lambda: chamadas.append(1)
        self.rodada(3)
        self.rodada(3)
        self.assertEqual(chamadas, [])
        self.assertNotIn("firstmate_reply", self.kinds())


if __name__ == "__main__":
    unittest.main()
