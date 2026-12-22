import importlib.util
import subprocess
import sys
import unittest

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

TEM_CV2 = importlib.util.find_spec("cv2") is not None and importlib.util.find_spec("scipy") is not None

if (TEM_NUMPY and TEM_CV2) or NO_CI:
    import numpy as np
    from scipy import ndimage

    from scripts.video.conferir import morfologia


def manchas(semente, forma=(90, 130), densidade=0.5):
    azar = np.random.default_rng(semente)
    base = azar.random(forma) < densidade
    return ndimage.binary_dilation(base, iterations=int(azar.integers(0, 3))) if semente % 3 else base


def niveis(semente, forma=(90, 130)):
    azar = np.random.default_rng(semente)
    q = azar.integers(10, 14, forma).astype(np.uint8)
    q[10:50, 20:90] = 12
    q[60:80, 5:60] = azar.integers(0, 2) * 40 + 12
    return q


@unittest.skipUnless(TEM_CV2 or NO_CI, "precisa de opencv e scipy")
@exige_numpy
class MorfologiaIgualAoScipy(unittest.TestCase):
    def test_erosao_dilatacao_abertura_e_fechamento_com_borda_zero(self):
        for semente in range(30):
            m = manchas(semente)
            for forma in ((5, 5), (3, 9), (3, 3), (1, 7)):
                est = np.ones(forma, bool)
                self.assertTrue((morfologia.erodir(m, forma) == ndimage.binary_erosion(m, est, border_value=0)).all(), (semente, forma))
                self.assertTrue((morfologia.dilatar(m, forma) == ndimage.binary_dilation(m, est, border_value=0)).all(), (semente, forma))
                self.assertTrue((morfologia.abrir(m, forma) == ndimage.binary_opening(m, est)).all(), (semente, forma))
                self.assertTrue((morfologia.fechar(m, forma) == ndimage.binary_closing(m, est, border_value=0)).all(), (semente, forma))

    def test_rotulos_particionam_igual_ao_scipy_com_a_mesma_ligacao(self):
        for semente in range(40):
            m = manchas(semente, densidade=0.3)
            for ligacao, estrutura in ((morfologia.QUATRO, None), (morfologia.OITO, np.ones((3, 3), bool))):
                esperado, n_esperado = ndimage.label(m, structure=estrutura)
                rot, n = morfologia.rotular(m, ligacao)
                self.assertEqual(n, n_esperado)
                self.assertEqual(set(zip(rot[m].tolist(), esperado[m].tolist())).__len__(), n)

    def test_rotulos_e_caixas_saem_na_ordem_do_scipy_sem_ordenar(self):
        for semente in range(40):
            m = manchas(semente, densidade=0.2)
            for ligacao, estrutura in ((morfologia.QUATRO, None), (morfologia.OITO, np.ones((3, 3), bool))):
                rot_esperado, _ = ndimage.label(m, structure=estrutura)
                esperado = ndimage.find_objects(rot_esperado)
                rot, caixas = morfologia.objetos(m, ligacao)
                self.assertTrue((rot == rot_esperado).all(), (semente, ligacao))
                self.assertEqual(caixas, esperado, (semente, ligacao))

    def test_mutante_dois_objetos_em_l_entrelacados_saem_na_ordem_do_primeiro_pixel(self):
        m = np.zeros((30, 40), bool)
        m[11:21, 10:12] = True
        m[19:21, 10:30] = True
        m[10:12, 14:35] = True
        m[10:20, 33:35] = True
        rot_esperado, n = ndimage.label(m, structure=np.ones((3, 3), bool))
        rot, caixas = morfologia.objetos(m, morfologia.OITO)
        self.assertTrue((rot == rot_esperado).all())
        self.assertEqual(caixas, ndimage.find_objects(rot_esperado))
        self.assertEqual(caixas[0][0].start, 10)

    def test_caixas_iguais_as_de_objetos_no_mesmo_dado_e_na_mesma_ordem(self):
        for semente in range(40):
            m = manchas(semente, densidade=0.2)
            for ligacao in (morfologia.QUATRO, morfologia.OITO):
                self.assertEqual(morfologia.caixas(m, ligacao), morfologia.objetos(m, ligacao)[1], (semente, ligacao))

    def test_mutante_caixas_dos_dois_l_entrelacados_saem_na_ordem_do_primeiro_pixel(self):
        m = np.zeros((30, 40), bool)
        m[11:21, 10:12] = True
        m[19:21, 10:30] = True
        m[10:12, 14:35] = True
        m[10:20, 33:35] = True
        caixas = morfologia.caixas(m, morfologia.OITO)
        self.assertEqual(caixas, morfologia.objetos(m, morfologia.OITO)[1])
        o_de_cima = np.zeros((12, 12), bool)
        o_de_cima[8, 2:5] = o_de_cima[1, 9:11] = True
        self.assertEqual([c[0].start for c in morfologia.caixas(o_de_cima, morfologia.OITO)], [1, 8])

    def test_caixas_sem_objeto_e_com_mascara_cheia(self):
        self.assertEqual(morfologia.caixas(np.zeros((20, 20), bool), morfologia.OITO), [])
        self.assertEqual(morfologia.caixas(np.ones((7, 9), bool), morfologia.OITO), [(slice(0, 7), slice(0, 9))])

    def test_mascara_toda_ligada_e_um_objeto_so(self):
        rot, caixas = morfologia.objetos(np.ones((7, 9), bool), morfologia.OITO)
        self.assertTrue((rot == 1).all())
        self.assertEqual(caixas, [(slice(0, 7), slice(0, 9))])

    def test_sem_objeto_nao_devolve_caixa(self):
        _, caixas = morfologia.objetos(np.zeros((20, 20), bool), morfologia.OITO)
        self.assertEqual(caixas, [])

    def test_lisos_como_maximo_igual_ao_minimo_da_vizinhanca(self):
        for semente in range(30):
            q = niveis(semente)
            esperado = ndimage.maximum_filter(q, size=3) == ndimage.minimum_filter(q, size=3)
            self.assertTrue((morfologia.lisos(q) == esperado).all(), semente)

    def test_o_opencv_roda_com_no_maximo_dois_threads_em_qualquer_processo_da_conferencia(self):
        codigo = "import cv2; cv2.setNumThreads(8); from scripts.video.conferir import morfologia; print(cv2.getNumThreads())"
        saida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True).stdout
        self.assertEqual(morfologia.THREADS_DO_OPENCV, 2)
        self.assertLessEqual(int(saida), morfologia.THREADS_DO_OPENCV)


if __name__ == "__main__":
    unittest.main()
