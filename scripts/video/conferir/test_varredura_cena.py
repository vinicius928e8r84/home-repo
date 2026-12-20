import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import varredura_cena

CENAS = [{"ini": 0.0, "fim": 2.0, "chave": "A"}, {"ini": 2.0, "fim": None, "chave": "B"}]


def feito(k):
    achado = (k, 100, [{"caixa": [0, 0, 4, 4], "nivel": 100, "delta": 5, "area": 16}], [], None)
    return 20, [achado], np.full((1, 3, 4), k, np.uint8)


@exige_numpy
class VarreduraPorCena(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.medidos = []

    def medir(self, video, janelas, trecho):
        self.medidos.append(trecho)
        return feito(trecho[0] + 1)

    def varrer(self, cenas, janelas=None):
        c = SimpleNamespace(video="v.mp4")
        with mock.patch.object(varredura_cena.por_cena, "cenas", return_value=cenas), mock.patch.object(varredura_cena, "medir_cena", self.medir):
            return varredura_cena.varrer(c, janelas, self.pasta.name, "sig")

    def test_cada_cena_vira_um_trecho_de_quadros_sem_buraco(self):
        self.varrer(CENAS)
        self.assertEqual(self.medidos, [(0, 20), (20, None)])

    def test_cena_com_a_mesma_chave_vem_do_cache_e_a_mudada_mede_de_novo(self):
        primeiro = self.varrer(CENAS)
        trocada = [CENAS[0], {**CENAS[1], "chave": "C"}]
        self.medidos.clear()
        segundo = self.varrer(trocada)
        self.assertEqual(self.medidos, [(20, None)])
        self.assertEqual(primeiro, segundo)
        self.assertEqual(primeiro["quadros"], 40)

    def test_cena_acima_do_limite_nao_e_guardada_e_mede_de_novo(self):
        with mock.patch.object(varredura_cena, "LIMITE_BYTES", 5):
            self.varrer(CENAS)
            self.varrer(CENAS)
        self.assertEqual(self.medidos, [(0, 20), (20, None)] * 2)

    def test_o_limite_e_de_200_mb(self):
        self.assertEqual(varredura_cena.LIMITE_BYTES, 200 * 1024 * 1024)

    def test_cena_no_limite_e_guardada(self):
        with mock.patch.object(varredura_cena, "LIMITE_BYTES", 12):
            self.varrer(CENAS)
            self.varrer(CENAS)
        self.assertEqual(self.medidos, [(0, 20), (20, None)])

    def test_sem_janelas_a_cena_mede_sem_janelas_e_o_codigo_novo_mede_de_novo(self):
        recebidas = []
        self.medir = lambda video, janelas, trecho: recebidas.append(janelas) or feito(1)
        self.varrer(CENAS[:1])
        self.assertEqual(recebidas, [None])
        c = SimpleNamespace(video="v.mp4")
        with mock.patch.object(varredura_cena.por_cena, "cenas", return_value=CENAS[:1]), mock.patch.object(varredura_cena, "medir_cena", self.medir):
            varredura_cena.varrer(c, None, self.pasta.name, "outra")
        self.assertEqual(len(recebidas), 2)

    def test_cada_quadro_guardado_volta_com_a_sua_amostra_e_a_sua_seta(self):
        dois = (20, [(1, 100, [], [], [1, 2, 3, 4]), (2, 100, [], [], None)], np.stack([np.full((3, 4), 7, np.uint8), np.full((3, 4), 9, np.uint8)]))
        juntados = []
        with mock.patch.object(varredura_cena.Varredura, "juntar", lambda self, k, m: juntados.append((k, int(m["s"][0, 0]), m["seta"]))):
            self.medir = lambda *a: dois
            self.varrer(CENAS[:1])
        self.assertEqual(juntados, [(1, 7, [1, 2, 3, 4]), (2, 9, None)])

    def test_o_resultado_guardado_volta_igual(self):
        destino = varredura_cena.cache.caminho(self.pasta.name, "x", "k", "npz")
        varredura_cena.guardar_cena(destino, feito(3))
        total, achados, s = varredura_cena.ler_cena(destino)
        self.assertEqual((total, achados[0][0], achados[0][2][0]["caixa"]), (20, 3, [0, 0, 4, 4]))
        self.assertTrue((s == 3).all())

    def test_a_amostra_guardada_vai_comprimida(self):
        destino = varredura_cena.cache.caminho(self.pasta.name, "x", "k", "npz")
        varredura_cena.guardar_cena(destino, (1, [], np.zeros((4, 100, 100), np.uint8)))
        self.assertLess(destino.stat().st_size, 4 * 100 * 100 // 10)

    def test_so_as_janelas_que_tocam_a_cena_entram_na_chave_dela(self):
        self.varrer(CENAS, [(0.5, 1.0), (5.0, 6.0)])
        self.medidos.clear()
        self.varrer(CENAS, [(0.5, 1.0), (7.0, 8.0)])
        self.assertEqual(self.medidos, [(20, None)])


if __name__ == "__main__":
    unittest.main()
