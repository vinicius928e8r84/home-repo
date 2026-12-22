import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import fundo
    from scripts.video.conferir.base import Relatorio
    from scripts.video.conferir.varredura import Varredura

TAXA = 10


def mapa():
    return np.full((1080, 1920), 12, np.uint8)


def com_painel(nivel, area=(300, 200, 400, 300), base=None):
    largura, altura, x, y = area
    q = mapa() if base is None else base.copy()
    q[y:y + altura, x:x + largura] = nivel
    return q


def moldura(nivel):
    q = np.full((1080, 1920), nivel, np.uint8)
    q[150:930, 150:1770] = 12
    return q


def com_halo(nivel, halo, area=(300, 200, 400, 300)):
    largura, altura, x, y = area
    q = mapa()
    q[y - 12:y + altura + 12, x - 12:x + largura + 12] = halo
    q[y:y + altura, x:x + largura] = nivel
    return q


def em_pedacos(nivel):
    q = mapa()
    for x in (200, 600, 1000):
        q[300:400, x:x + 100] = nivel
    return q


def varrer(quadros):
    v = Varredura()
    for k, q in enumerate(quadros):
        v.quadro(k, q)
    return v.resultado()


@exige_numpy
class FundoUnico(unittest.TestCase):
    def conferir(self, quadros):
        c = SimpleNamespace(rel=Relatorio())
        fundo.conferir_fundo(c, varrer(quadros))
        return c.rel.itens[0]

    def test_painel_de_nivel_16_por_1_s_num_mapa_de_12_reprova(self):
        item = self.conferir([com_painel(16)] * 10)
        self.assertEqual(item["estado"], "aviso")
        self.assertIn("nível 16", item["detalhes"][0])
        self.assertIn("00:00.00–00:01.00", item["detalhes"][0])

    def test_o_mesmo_painel_no_nivel_do_mapa_ou_um_acima_passa(self):
        for nivel in (12, 13):
            self.assertEqual(self.conferir([com_painel(nivel)] * 10)["estado"], "ok", nivel)

    def test_painel_pequeno_ou_curto_passa(self):
        self.assertEqual(self.conferir([com_painel(16, (50, 50, 400, 300))] * 10)["estado"], "ok")
        self.assertEqual(self.conferir([com_painel(16)] + [mapa()] * 9)["estado"], "ok")

    def test_painel_no_limite_de_tempo(self):
        self.assertEqual(self.conferir([com_painel(16)] * 2 + [mapa()] * 8)["estado"], "ok")
        self.assertEqual(self.conferir([com_painel(16)] * 3 + [mapa()] * 7)["estado"], "aviso")

    def test_o_canto_do_dono_nao_conta(self):
        self.assertEqual(self.conferir([com_painel(30, (400, 300, 1500, 760))] * 10)["estado"], "ok")

    def test_o_canto_do_dono_nao_conta_nem_no_nivel_16(self):
        self.assertEqual(self.conferir([com_painel(16, (400, 300, 1500, 760))] * 10)["estado"], "ok")

    def test_quadro_inteiro_de_outro_cinza_nao_e_painel(self):
        self.assertEqual(self.conferir([np.full((1080, 1920), 20, np.uint8)] * 10)["estado"], "sem medida")

    def test_painel_cuja_caixa_e_o_quadro_inteiro_reprova(self):
        item = self.conferir([moldura(16)] * 10)
        self.assertEqual(item["estado"], "aviso")
        self.assertIn("1920×1080", item["detalhes"][0])

    def test_a_diferenca_vai_ate_14_niveis(self):
        self.assertEqual(self.conferir([com_painel(26)] * 10)["estado"], "aviso")
        self.assertEqual(self.conferir([com_halo(30, 21)] * 10)["estado"], "ok")

    def test_pedacos_menores_que_o_minimo_nao_somam(self):
        self.assertEqual(self.conferir([em_pedacos(16)] * 10)["estado"], "ok")

    def test_nivel_baixo_demais_nao_e_fundo(self):
        self.assertEqual(self.conferir([com_painel(5)] * 10)["estado"], "ok")
        self.assertEqual(self.conferir([com_painel(6)] * 10)["estado"], "aviso")

    def test_painel_com_borda_de_alto_contraste_e_conteudo_e_passa(self):
        self.assertEqual(self.conferir([com_halo(16, 200)] * 10)["estado"], "ok")
        self.assertEqual(self.conferir([com_halo(16, 14)] * 10)["estado"], "aviso")

    def test_sem_quadro_de_mapa_fica_como_nao_medido(self):
        degrade = np.tile(np.linspace(0, 255, 1920).astype(np.uint8), (1080, 1))
        self.assertEqual(self.conferir([degrade] * 3)["estado"], "sem medida")

    def test_o_painel_a_cada_nivel_diz_a_diferenca(self):
        dado = varrer([com_painel(20)] * 5)["fundo"]
        self.assertEqual((dado[0]["nivel"], dado[0]["delta"]), (20, 8))

    def test_dois_paineis_ao_mesmo_tempo_sao_dois_achados(self):
        dois = com_painel(16, base=com_painel(18, (300, 200, 1000, 600)))
        self.assertEqual(len(varrer([dois] * 5)["fundo"]), 2)


@exige_numpy
class LigacaoDoFundo(unittest.TestCase):
    def test_mutante_duas_manchas_que_so_se_tocam_na_diagonal_nao_formam_um_painel(self):
        s = np.full((540, 960), 12, np.uint8)
        s[80:280, 80:280] = 40
        liso = np.zeros(s.shape, bool)
        liso[100:160, 100:160] = True
        liso[160:220, 160:220] = True
        self.assertEqual(fundo.regioes_do_nivel(s, liso, 40, 12), [])
        liso[160:220, 160:220] = False
        liso[100:220, 100:160] = True
        liso[100:160, 100:220] = True
        self.assertEqual([r["caixa"] for r in fundo.regioes_do_nivel(s, liso, 40, 12)], [[200, 200, 440, 440]])


if __name__ == "__main__":
    unittest.main()
