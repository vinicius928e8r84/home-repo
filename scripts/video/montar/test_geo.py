import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.exige_numpy import exige_numpy

PERFIL_80 = [[720, 740, 1536, 1686], [740, 760, 1504, 1718], [760, 780, 1482, 1740], [780, 800, 1470, 1754], [800, 820, 1468, 1762],
             [820, 840, 1468, 1764], [840, 860, 1470, 1766], [860, 880, 1458, 1768], [880, 900, 1448, 1766], [900, 920, 1438, 1762],
             [920, 940, 1424, 1768], [940, 960, 1416, 1772], [960, 980, 1410, 1776], [980, 1000, 1406, 1780], [1000, 1020, 1316, 1782],
             [1020, 1040, 1292, 1784], [1040, 1060, 1258, 1776], [1060, 1080, 1254, 1780]]
PERFIL_38 = [[700, 720, 1566, 1670], [720, 740, 1526, 1694], [740, 760, 1506, 1716], [760, 780, 1496, 1734], [780, 800, 1494, 1742],
             [800, 820, 1280, 1748], [820, 840, 1222, 1754], [840, 860, 1194, 1752], [860, 880, 1166, 1752], [880, 900, 1138, 1750],
             [900, 920, 1120, 1760], [920, 940, 1120, 1814], [940, 960, 1126, 1818], [960, 980, 1136, 1838], [980, 1000, 1136, 1846],
             [1000, 1020, 1192, 1854], [1020, 1040, 1192, 1860], [1040, 1060, 1192, 1866], [1060, 1080, 1192, 1874]]
CAIXA_80, CAIXA_38 = [1248, 720, 1790, 1080], [1114, 704, 1880, 1080]
ULTIMA_LINHA_80, LINHA_DE_CIMA_80 = [150, 698, 1310, 760], [150, 614, 1310, 698]
LINHA_38 = [540, 736, 1160, 782]


def _cena(*caixas):
    return {9: {"revelar": {"elementos": [{"caixa": c} for c in caixas]}}, 4: {}}


@exige_numpy
class CaixaDoDonoSemLinhaCortada(unittest.TestCase):
    def test_peca_80_a_linha_dos_seis_passos_sai_da_caixa(self):
        from scripts.video.montar.geo import sem_linha_cortada
        self.assertEqual(sem_linha_cortada(CAIXA_80, PERFIL_80, [LINHA_DE_CIMA_80, ULTIMA_LINHA_80]), [1310, 720, 1790, 1080])

    def test_peca_37_a_linha_do_slop_cannon_sai_da_caixa(self):
        from scripts.video.montar.geo import sem_linha_cortada
        self.assertEqual(sem_linha_cortada(CAIXA_38, PERFIL_38, [LINHA_38]), [1160, 704, 1880, 1080])

    def test_mutante_linha_que_nao_toca_a_caixa_ou_cabe_inteira_nela_nao_mexe(self):
        from scripts.video.montar.geo import sem_linha_cortada
        for linha in (LINHA_DE_CIMA_80, [1400, 800, 1500, 830], [1248, 720, 1790, 1080], [150, 698, 1248, 760], [150, 698, 1310, 720]):
            with self.subTest(linha=linha):
                self.assertEqual(sem_linha_cortada(CAIXA_80, PERFIL_80, [linha]), CAIXA_80)

    def test_mutante_corta_do_lado_que_tira_menos_do_dono(self):
        from scripts.video.montar.geo import sem_linha_cortada
        self.assertEqual(sem_linha_cortada(CAIXA_80, PERFIL_80, [[1300, 700, 1800, 725]]), [1248, 726, 1790, 1080])
        self.assertEqual(sem_linha_cortada(CAIXA_80, PERFIL_80, [[1300, 700, 1800, 1000]]), [1248, 1000, 1790, 1080])
        self.assertEqual(sem_linha_cortada([1248, 720, 1790, 1080], [[720, 1080, 1500, 1700]], [[1200, 900, 1300, 960]]), [1300, 720, 1790, 1080])

    def test_mutante_a_borda_cai_em_pixel_par(self):
        from scripts.video.montar.geo import sem_linha_cortada
        self.assertEqual(sem_linha_cortada(CAIXA_80, PERFIL_80, [[150, 698, 1311, 760]]), [1312, 720, 1790, 1080])
        self.assertEqual(sem_linha_cortada(CAIXA_80, PERFIL_80, [[1301, 700, 1800, 725]]), [1248, 726, 1790, 1080])
        self.assertEqual(sem_linha_cortada(CAIXA_80, [[720, 1080, 1250, 1300]], [[1401, 900, 1900, 960]]), [1248, 720, 1400, 1080])
        self.assertEqual(sem_linha_cortada(CAIXA_80, [[720, 1080, 1500, 1700]], [[1300, 1001, 1800, 1100]]), [1248, 720, 1790, 1000])

    def test_mutante_todas_as_linhas_contam_e_a_caixa_nunca_some(self):
        from scripts.video.montar.geo import sem_linha_cortada
        a, b = [150, 698, 1310, 760], [1700, 900, 1900, 940]
        self.assertEqual(sem_linha_cortada(CAIXA_80, PERFIL_80, [a, b]), [1310, 720, 1700, 1080])
        perfil, caixa, c, d = [[700, 1080, 1000, 1900]], [1000, 700, 1900, 1080], [1100, 800, 1200, 830], [900, 750, 1150, 1080]
        for ordem in ([c, d], [d, c]):
            with self.subTest(ordem=ordem):
                self.assertEqual(sem_linha_cortada(caixa, perfil, ordem), [1200, 700, 1900, 1080])
        with self.assertRaises(ErroDeMontagem):
            sem_linha_cortada(CAIXA_80, PERFIL_80, [[0, 0, 1920, 1080]])

    def test_mutante_a_chave_do_geo_muda_com_as_linhas_da_cena(self):
        from scripts.video.montar.geo import chave_do_trecho
        t = {"fonte": "f", "inicio": 1.0, "fim": 2.0, "cena": 9}
        P1 = SimpleNamespace(cenas=_cena(ULTIMA_LINHA_80))
        P2 = SimpleNamespace(cenas=_cena(LINHA_DE_CIMA_80))
        self.assertNotEqual(chave_do_trecho(P1, t), chave_do_trecho(P2, t))
        self.assertEqual(chave_do_trecho(P1, t), chave_do_trecho(SimpleNamespace(cenas=_cena(ULTIMA_LINHA_80)), t))

    def test_mutante_a_entrada_do_geo_grava_a_caixa_ja_afastada(self):
        from scripts.video.montar import geo
        medida = {"fundo": 12, "dono": CAIXA_80, "solto": False, "desenho": None, "perfil": PERFIL_80}
        P = SimpleNamespace(cenas=_cena(LINHA_DE_CIMA_80, ULTIMA_LINHA_80), fontes={"f": SimpleNamespace(video="v.mp4")},
                            pd=SimpleNamespace(), cfg={})
        t = {"fonte": "f", "inicio": 1.0, "fim": 2.0, "cena": 9}
        with mock.patch.object(geo, "medir", return_value=medida):
            e = geo._entrada(P, t, {})
        self.assertEqual((e["dono"], e["perfil"]), ([1310, 720, 1790, 1080], PERFIL_80))
        sem_dono = dict(medida, dono=None)
        with mock.patch.object(geo, "medir", return_value=sem_dono):
            self.assertIsNone(geo._entrada(P, t, {})["dono"])

    def test_mutante_zoom_com_caixa_velha(self):
        import numpy as np
        from scripts.video.montar import geo
        desenho = np.zeros((540, 960), bool)
        desenho[400:500, 630:640] = True
        medida = {"fundo": 12, "dono": CAIXA_80, "solto": True, "desenho": desenho, "perfil": PERFIL_80}
        P = SimpleNamespace(cenas=_cena(LINHA_DE_CIMA_80, ULTIMA_LINHA_80), fontes={"f": SimpleNamespace(video="v.mp4")},
                            pd=SimpleNamespace(zoom=SimpleNamespace(niveis=[1], em_cima_max=0), quadro=SimpleNamespace(largura=1920)), cfg={})
        t = {"fonte": "f", "inicio": 1.0, "fim": 2.0, "cena": 9}
        with mock.patch.object(geo, "medir", return_value=medida):
            e = geo._entrada(P, t, {})
        self.assertEqual(e["dono"], [1310, 720, 1790, 1080])
        self.assertTrue(e["zoom_ok"])


if __name__ == "__main__":
    unittest.main()
