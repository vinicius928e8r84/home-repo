import unittest
from types import SimpleNamespace


class TrechoSemMapaPronto(unittest.TestCase):
    def test_trecho_marcado_nao_usa_o_mapa_pronto_da_cena(self):
        from scripts.video.montar.compor import _mapa_da_cena
        mapa = {"arquivo": "m.mp4"}
        P = SimpleNamespace(cenas={8: {"mapa": mapa}}, trechos=[{"sem_mapa_pronto": False}, {"sem_mapa_pronto": True}])
        self.assertIs(_mapa_da_cena(P, {"cena": 8, "k": 0}), mapa)
        self.assertIsNone(_mapa_da_cena(P, {"cena": 8, "k": 1}))

    def test_ancoras_do_trecho_trocam_as_da_cena(self):
        from scripts.video.montar.compor import _mapa_da_cena
        P = SimpleNamespace(cenas={8: {"mapa": {"arquivo": "m.mp4", "ancoras": [[1, 2, 0]]}}}, trechos=[{"ancoras_do_mapa": [[5, 6, 1.5]]}, {}])
        self.assertEqual(_mapa_da_cena(P, {"cena": 8, "k": 0}), {"arquivo": "m.mp4", "ancoras": [[5, 6, 1.5]]})
        self.assertEqual(_mapa_da_cena(P, {"cena": 8, "k": 1})["ancoras"], [[1, 2, 0]])


if __name__ == "__main__":
    unittest.main()
