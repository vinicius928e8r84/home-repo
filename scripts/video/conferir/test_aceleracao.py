import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import aceleracao
    from scripts.video.montar import velocidade
    from scripts.video.conferir.base import Relatorio


def parte(*velocidades, base=1.09, ppms=None, cenas=None):
    from scripts.video.montar.test_aceleracao import _P
    return _P(*velocidades, base=base, ppms=ppms, cenas=cenas)


@exige_numpy
class Trava(unittest.TestCase):
    def conferir(self, velocidades, real=None, duracao_s=2.0, **mais):
        P = parte(*velocidades, **mais)
        segs = [{"k": k, "n": int(duracao_s * 30), "t": k * duracao_s} for k in range(len(velocidades))]
        total = duracao_s * len(velocidades)
        c = SimpleNamespace(parte=P, rel=Relatorio())
        with mock.patch.object(aceleracao, "plano", return_value=(segs, total)), mock.patch.object(velocidade, "plano", return_value=(segs, total)), mock.patch.object(aceleracao, "velocidade_do_video", return_value=real):
            aceleracao.conferir_aceleracao(c)
        return c.rel.itens

    def estados(self, *args, **kw):
        return [i["estado"] for i in self.conferir(*args, **kw)]

    def test_trechos_na_base_e_o_video_na_mesma_velocidade_passam(self):
        self.assertEqual(self.estados([None, None, None], 1.09), ["ok", "ok"])
        self.assertEqual(self.estados([1.09, 1.09, 1.3], 1.157), ["ok", "ok"])

    def test_mutante_um_trecho_a_1_31_reprova(self):
        itens = self.conferir([1.09, 1.31, 1.09], 1.16)
        self.assertEqual([i["estado"] for i in itens], ["falha", "ok"])
        self.assertIn("trecho 2 (cena 2): 1.31 vez a gravação, teto 1.30", itens[0]["detalhes"][0])

    def test_mutante_tudo_a_1_30_reprova_pela_mediana(self):
        itens = self.conferir([1.3, 1.3, 1.3], 1.3)
        self.assertEqual([i["estado"] for i in itens], ["falha", "ok"])
        self.assertIn("mediana dos 3 trechos é 1.30", itens[0]["detalhes"][0])

    def test_mutante_trecho_a_0_80_reprova_e_a_1_05_sem_motivo_tambem(self):
        itens = self.conferir([1.09, 0.8, 1.09], 1.0)
        self.assertEqual(itens[0]["estado"], "falha")
        self.assertIn("trecho 2 (cena 2): velocidade 0.80, abaixo de 1.00", itens[0]["detalhes"][0])
        itens = self.conferir([1.09, 1.05, 1.09], 1.077)
        self.assertEqual(itens[0]["estado"], "falha")
        self.assertIn("velocidade 1.05, abaixo da base 1.09 sem motivo", itens[0]["detalhes"][0])

    def test_mutante_trecho_que_desceu_pelos_185_passa_com_o_degrau_largo_ao_lado(self):
        self.assertEqual(self.estados([1.0, 1.09], 1.045, ppms=(190, 100), cenas=(1, 1)), ["ok", "ok"])
        self.assertEqual(self.estados([1.0, 1.09], 1.045, ppms=(100, 100), cenas=(1, 1))[0], "falha")
        self.assertEqual(self.estados([1.05, 1.09], 1.07, ppms=(175, 100), cenas=(1, 1)), ["ok", "ok"])
        self.assertEqual(self.estados([1.04, 1.09], 1.065, ppms=(175, 100), cenas=(1, 1))[0], "falha")

    def test_mutante_video_que_corre_mais_que_a_lista_reprova(self):
        itens = self.conferir([1.09, 1.09, 1.09], 1.3)
        self.assertEqual([i["estado"] for i in itens], ["ok", "falha"])
        self.assertIn("o vídeo corre 1.300 vez a gravação e a lista de cortes diz 1.090", itens[1]["detalhes"][0])
        self.assertEqual(self.estados([1.09, 1.09, 1.09], 1.099), ["ok", "ok"])
        self.assertEqual(self.estados([1.09, 1.09, 1.09], 1.101), ["ok", "falha"])

    def test_a_media_da_lista_pesa_pelo_tempo_de_cada_trecho(self):
        segs = [{"k": 0, "n": 90, "t": 0.0}, {"k": 1, "n": 30, "t": 3.0}]
        for total, esperado in ((4.0, 4.0 / (3.0 + 1.0 / 1.3)), (5.0, 5.0 / (3.0 + 2.0 / 1.3))):
            P = parte(1.0, 1.3)
            with mock.patch.object(aceleracao, "plano", return_value=(segs, total)), mock.patch.object(velocidade, "plano", return_value=(segs, total)):
                self.assertAlmostEqual(aceleracao.velocidade_declarada(P), esperado, places=6)

    def test_sem_a_medida_do_video_o_segundo_item_passa_so_com_a_lista(self):
        itens = self.conferir([1.09, 1.09], None)
        self.assertEqual([i["estado"] for i in itens], ["ok", "ok"])
        self.assertIn("1.090 na lista", itens[1]["texto"])

    def test_sem_a_lista_de_cortes_nao_mede(self):
        c = SimpleNamespace(parte=None, rel=Relatorio())
        aceleracao.conferir_aceleracao(c)
        self.assertEqual([i["estado"] for i in c.rel.itens], ["sem medida"])
