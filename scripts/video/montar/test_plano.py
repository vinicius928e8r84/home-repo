import importlib.util
import unittest

TEM_NUMPY = importlib.util.find_spec("numpy") is not None


@unittest.skipUnless(TEM_NUMPY, "precisa de numpy (ambiente do montar)")
class Pecas(unittest.TestCase):
    def test_quietos_acha_os_silencios_com_o_minimo(self):
        import numpy as np

        from scripts.video.montar.plano import quietos
        db = np.array([-20.0] * 100 + [-60.0] * 40 + [-20.0] * 50 + [-60.0] * 10 + [-20.0] * 20, dtype=np.float32)
        self.assertEqual(quietos(db, -40.0, (0.0, 2.2), 0.3), [(1.0, 1.4)])
        self.assertEqual(len(quietos(db, -40.0, (0.0, 2.2), 0.05)), 2)

    def test_particao_da_legenda_respeita_o_teto(self):
        from scripts.video.montar import padrao
        from scripts.video.montar.legenda import partir
        ws = [{"w": w, "t": i * 0.3, "e": i * 0.3 + 0.2} for i, w in enumerate("the quick brown fox jumps over the lazy dog again".split())]
        blocos = partir(ws, 20, padrao.carregar())
        self.assertGreater(len(blocos), 1)
        self.assertEqual([w for b in blocos for w in b], ws)
        self.assertTrue(all(sum(len(w["w"]) for w in b) + len(b) - 1 <= 20 for b in blocos))

    def test_partir_nao_divide_o_que_cabe(self):
        from scripts.video.montar import padrao
        from scripts.video.montar.legenda import partir
        ws = [{"w": "hello", "t": 0.0, "e": 0.3}, {"w": "world", "t": 0.4, "e": 0.7}]
        self.assertEqual(partir(ws, 46, padrao.carregar()), [ws])

    def test_tempo_do_ass(self):
        from scripts.video.montar.ass import ass_t
        self.assertEqual(ass_t(0), "0:00:00.00")
        self.assertEqual(ass_t(3725.5), "1:02:05.50")
        self.assertEqual(ass_t(-1), "0:00:00.00")

    def test_inicio_e_fim_das_cenas(self):
        from scripts.video.montar.tempo import fim_das_cenas, inicio_das_cenas
        segs = [{"cena": 1, "t": 0, "n": 30}, {"cena": 1, "t": 1.0, "n": 30}, {"cena": 2, "t": 2.0, "n": 15}]
        self.assertEqual(inicio_das_cenas(segs), {1: 0, 2: 2.0})
        self.assertEqual(fim_das_cenas(segs, 30), {1: 2.0, 2: 2.5})

    def test_elemento_oculto_ou_apagado(self):
        from scripts.video.montar.tempo import alfa_do_elemento
        self.assertEqual(alfa_do_elemento({}, 0.22), 1.0)
        self.assertAlmostEqual(alfa_do_elemento({"antes": "apagado"}, 0.22), 0.78)


if __name__ == "__main__":
    unittest.main()
