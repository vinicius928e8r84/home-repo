import unittest

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao


TETO = 1100
CAIXA_DO_DONO_X = 1371
CENTRO_COM_DONO = 800
FOLGA = 10


@exige_numpy
class LegendaNuncaEncheALargura(unittest.TestCase):
    def test_mutante_teto_da_legenda_nunca_passa_de_1100(self):
        from scripts.video.montar.legenda_largura import largura_livre
        pd = _padrao()
        self.assertLessEqual(pd.legenda.largura_max, TETO)
        self.assertLessEqual(largura_livre(pd), TETO)
        larga = _padrao(legenda__largura_max=1920)
        self.assertGreater(largura_livre(larga), TETO)

    def test_mutante_legenda_com_a_tela_toda_livre_fica_centrada(self):
        from scripts.video.montar.legenda_largura import margens
        pd = _padrao()
        esq, dir_ = margens(pd, pd.quadro.largura // 2)
        self.assertEqual(esq, dir_)
        self.assertGreaterEqual(esq, pd.legenda.margem_lado)

    def test_mutante_legenda_ao_lado_do_dono_fica_a_esquerda_da_caixa_dele(self):
        from scripts.video.montar.legenda_largura import margens
        pd = _padrao()
        esq, dir_ = margens(pd, CENTRO_COM_DONO)
        borda_direita = pd.quadro.largura - dir_ + pd.legenda.contorno
        self.assertLessEqual(borda_direita + FOLGA, CAIXA_DO_DONO_X)
        self.assertEqual(esq + (pd.quadro.largura - esq - dir_) // 2, CENTRO_COM_DONO)

    def test_teto_vale_para_quadro_vertical(self):
        from types import SimpleNamespace
        from scripts.video.montar.legenda_largura import largura_livre
        pd = _padrao()
        vertical = SimpleNamespace(quadro=SimpleNamespace(largura=1080, altura=1920), legenda=pd.legenda)
        self.assertLessEqual(largura_livre(vertical), 1080 - 2 * pd.legenda.margem_lado)
        self.assertLess(largura_livre(vertical), 1080)


if __name__ == "__main__":
    unittest.main()
