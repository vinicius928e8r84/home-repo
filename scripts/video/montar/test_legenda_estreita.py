import unittest

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao


@exige_numpy
class LegendaNuncaEncheALargura(unittest.TestCase):
    def test_mutante_legenda_com_a_tela_toda_livre_respeita_o_teto(self):
        from scripts.video.montar.legenda_largura import largura_livre, margens
        pd = _padrao()
        teto = pd.legenda.largura_max
        self.assertLessEqual(largura_livre(pd), teto)
        esq, dir_ = margens(pd, pd.quadro.largura // 2)
        self.assertEqual(esq, dir_)
        self.assertGreaterEqual(esq, pd.legenda.margem_lado)

    def test_mutante_legenda_ao_lado_do_dono_nao_chega_na_camera(self):
        from scripts.video.montar.legenda_largura import margens
        pd = _padrao()
        esq, dir_ = margens(pd, 800)
        borda_direita = pd.quadro.largura - dir_
        self.assertLessEqual(borda_direita, pd.legenda.camera_x)
        self.assertGreaterEqual(esq, pd.legenda.corte_vertical[0])

    def test_teto_vale_para_quadro_vertical(self):
        from types import SimpleNamespace
        from scripts.video.montar.legenda_largura import largura_livre
        pd = _padrao()
        vertical = SimpleNamespace(quadro=SimpleNamespace(largura=1080, altura=1920), legenda=pd.legenda)
        self.assertLessEqual(largura_livre(vertical), 1080 - 2 * pd.legenda.margem_lado)
        self.assertLess(largura_livre(vertical), 1080)


if __name__ == "__main__":
    unittest.main()
