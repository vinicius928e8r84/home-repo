import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import cortes


def trecho(fonte, inicio, fim, emenda="."):
    return {"fonte": fonte, "inicio": inicio, "fim": fim, "cena": 1, "emenda": emenda, "tela": "camera", "texto": "t"}


def parte(trechos):
    return SimpleNamespace(trechos=trechos, pd=SimpleNamespace(ritmo=SimpleNamespace(velocidade=1.0), quadro=SimpleNamespace(fps=30)))


def seg(k, t, n, **extra):
    return {"k": k, "t": t, "n": n, "fim": ".", "fonte": "a", **extra}


@exige_numpy
class Enxerto(unittest.TestCase):
    def test_fim_sem_tom_de_sala_nao_tem_enxerto(self):
        self.assertIsNone(cortes.enxerto_de_tom(seg(0, 0.0, 30, f0=0), 30))

    def test_enxerto_e_o_que_passa_do_ponto_onde_o_original_acaba(self):
        s = seg(0, 0.0, 30, f0=0, tom=0.75)
        self.assertAlmostEqual(cortes.enxerto_de_tom(s, 30), 0.25)
        self.assertEqual(cortes.enxerto_de_tom(seg(0, 0.0, 30, f0=0, tom=1.5), 30), 0.0)


@exige_numpy
class Trechos(unittest.TestCase):
    def listar(self, trechos, segs):
        with mock.patch.object(cortes, "plano", return_value=(segs, None)):
            return cortes.trechos_no_video(parte(trechos))

    def test_trecho_seguinte_da_mesma_gravacao_sem_corte_continua(self):
        saida = self.listar([trecho("a", 1.0, 3.0, ","), trecho("a", 3.01, 5.0)], [seg(0, 0.0, 30, f0=0), seg(1, 1.0, 30, f0=30)])
        self.assertEqual([t["continua"] for t in saida], [True, False])

    def test_corte_com_enxerto_de_tom_de_sala_nao_continua_mesmo_com_o_vao_de_0_02_s(self):
        saida = self.listar([trecho("a", 1.0, 3.0), trecho("a", 3.0199, 5.0)], [seg(0, 0.0, 30, f0=0, tom=0.75), seg(1, 1.0, 30, f0=30)])
        self.assertEqual([t["continua"] for t in saida], [False, False])

    def test_corte_de_verdade_ou_outra_gravacao_nao_continua(self):
        saida = self.listar([trecho("a", 1.0, 3.0, ","), trecho("a", 3.5, 5.0), trecho("b", 5.0, 6.0)], [seg(0, 0.0, 30, f0=0), seg(1, 1.0, 30, f0=30), seg(2, 2.0, 30, f0=60)])
        self.assertEqual([t["continua"] for t in saida], [False, False, False])

    def test_enxerto_e_gravado_depois_chegam_ao_trecho(self):
        saida = self.listar([trecho("a", 1.0, 3.0)], [seg(0, 0.0, 30, f0=0, tom=0.75, gravado=0.1)])
        self.assertAlmostEqual(saida[0]["enxerto"], 0.25)
        self.assertEqual(saida[0]["gravado_depois"], 0.1)

    def test_peca_que_continua_o_original_sem_corte_nao_e_ponto_de_emenda(self):
        saida = self.listar([trecho("a", 1.0, 3.0)], [seg(0, 0.0, 30, f0=30), seg(0, 1.0, 20, f0=60)])
        self.assertEqual(saida[0]["internos"], [])
        self.assertEqual(saida[0]["t1"], 50 / 30)

    def test_peca_que_pula_no_original_ou_tem_corte_na_borda_segue_como_ponto_de_emenda(self):
        pulo = self.listar([trecho("a", 1.0, 3.0)], [seg(0, 0.0, 30, f0=30), seg(0, 1.0, 20, f0=90)])
        self.assertEqual(len(pulo[0]["internos"]), 1)
        com_tom = self.listar([trecho("a", 1.0, 3.0)], [seg(0, 0.0, 30, f0=30, tom=1.5), seg(0, 1.0, 20, f0=60)])
        self.assertEqual(len(com_tom[0]["internos"]), 1)
