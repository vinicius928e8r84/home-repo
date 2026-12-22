import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import bordas
    from scripts.video.conferir.base import Relatorio


def db_com_fala(trechos, n=2000):
    import numpy as np

    db = np.full(n, -60.0)
    for a, b in trechos:
        db[int(a / 0.005):int(b / 0.005)] = -15.0
    return db


@exige_numpy
class Folgas(unittest.TestCase):
    def test_quieto_ao_redor_mede_o_silencio_dos_dois_lados(self):
        fala = db_com_fala([(1.0, 2.0), (3.0, 4.0)]) > -30
        antes, depois = bordas.quieto_ao_redor(fala, 2.5)
        self.assertAlmostEqual(antes, 0.5, delta=0.011)
        self.assertAlmostEqual(depois, 0.5, delta=0.011)
        self.assertEqual(bordas.quieto_ao_redor(fala, 1.5), (0.0, 0.0))

    def conferencia(self, trecho, fala):
        parte = SimpleNamespace(pd=SimpleNamespace(ritmo=SimpleNamespace(pre=0.15, folga=0.30, folga_minima=0.08)), trechos=[{}])
        c = SimpleNamespace(parte=parte, rel=Relatorio(), db=lambda: db_com_fala(fala))
        with mock.patch.object(bordas, "trechos_no_video", return_value=[trecho]), mock.patch.object(bordas, "trocas_de_cena", return_value=[]):
            bordas.conferir_bordas(c)
        return c.rel

    def trecho(self, t0, t1, emenda="."):
        return {"k": 0, "num": 1, "cena": 1, "t0": t0, "t1": t1, "emenda": emenda, "internos": [], "continua": False}

    def test_folgas_certas_passam(self):
        rel = self.conferencia(self.trecho(1.0, 3.0), [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual([i["estado"] for i in rel.itens], ["ok", "ok"])

    def test_fim_com_menos_de_30_cs_e_comeco_curto_reprovam_os_dois(self):
        rel = self.conferencia(self.trecho(1.0, 3.0), [(1.05, 2.9), (3.1, 4.0)])
        self.assertEqual([i["estado"] for i in rel.itens], ["falha", "falha"])
        self.assertIn("antes da fala medidos no som", rel.itens[1]["detalhes"][0])

    def test_comeco_curto_so_pelo_plano_tambem_reprova(self):
        trecho = {**self.trecho(1.0, 3.0), "pre_plano": 0.0}
        rel = self.conferencia(trecho, [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual([i["estado"] for i in rel.itens], ["ok", "falha"])
        self.assertIn("0.00 s antes da primeira palavra na gravação", rel.itens[1]["detalhes"][0])

    def test_comeco_curto_nunca_vira_aviso(self):
        rel = self.conferencia(self.trecho(1.0, 3.0), [(1.02, 2.5), (6.0, 7.0)])
        self.assertNotIn("aviso", [i["estado"] for i in rel.itens])
        self.assertEqual(len(rel.falhas()), 1)

    def test_mutante_comeco_completado_com_tom_de_sala_passa_e_e_listado(self):
        trecho = {**self.trecho(1.0, 3.0), "pre_plano": 0.15, "gravado_antes": 0.02}
        rel = self.conferencia(trecho, [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual(rel.itens[1]["estado"], "ok")
        self.assertIn("só tem 0.02 s de silêncio antes da primeira palavra", rel.itens[1]["detalhes"][0])
        self.assertIn("leva 0.13 s de tom de sala", rel.itens[1]["detalhes"][0])
        curto = self.conferencia({**trecho, "pre_plano": 0.02}, [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual(curto.itens[1]["estado"], "falha")
        self.assertNotIn("tom de sala", curto.itens[1]["detalhes"][0])
        inteiro = self.conferencia(self.trecho(1.0, 3.0), [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual(inteiro.itens[1]["detalhes"], [])

    def test_fim_sem_enxerto_nao_entra_na_lista_de_tom_de_sala(self):
        trecho = {**self.trecho(1.0, 3.0), "gravado_depois": 0.32}
        rel = self.conferencia(trecho, [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual(rel.itens[0]["detalhes"], [])

    def test_fim_completado_com_tom_de_sala_passa_e_e_listado(self):
        trecho = {**self.trecho(1.0, 3.0), "gravado_depois": 0.12, "enxerto": 0.18}
        rel = self.conferencia(trecho, [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual(rel.itens[0]["estado"], "ok")
        self.assertIn("tom de sala", rel.itens[0]["detalhes"][0])
        self.assertIn("0.12", rel.itens[0]["detalhes"][0])

    def test_corte_no_meio_da_frase_sem_silencio_depois_reprova(self):
        rel = self.conferencia(self.trecho(1.0, 3.0, ","), [(1.2, 2.95), (3.0, 4.0)])
        self.assertEqual(rel.itens[0]["estado"], "falha")
        self.assertIn("trecho 1 (cena 1, corte em 00:03.00)", rel.itens[0]["detalhes"][0])

    def test_virgula_com_silencio_de_30_cs_passa(self):
        rel = self.conferencia(self.trecho(1.0, 3.0, ","), [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual(rel.itens[0]["estado"], "ok")

    def test_trecho_que_continua_na_mesma_gravacao_sem_corte_nao_pede_folga(self):
        rel = self.conferencia({**self.trecho(1.0, 3.0, ","), "continua": True}, [(1.2, 2.95), (3.0, 4.0)])
        self.assertEqual(rel.itens[0]["estado"], "ok")

    def test_tolerancia_e_de_3_cs_nos_dois_lados(self):
        self.assertEqual(self.conferencia(self.trecho(1.0, 3.0), [(1.2, 2.72), (6.0, 7.0)]).itens[0]["estado"], "ok")
        self.assertEqual(self.conferencia(self.trecho(1.0, 3.0), [(1.2, 2.76), (6.0, 7.0)]).itens[0]["estado"], "falha")
        self.assertEqual(self.conferencia(self.trecho(1.0, 3.0), [(1.2, 2.5), (6.0, 7.0)]).itens[1]["estado"], "ok")
        self.assertEqual(self.conferencia(self.trecho(1.0, 3.0), [(1.09, 2.5), (6.0, 7.0)]).itens[1]["estado"], "falha")

    def test_tom_de_sala_vem_do_enxerto_que_o_video_tem(self):
        trecho = {**self.trecho(1.0, 3.0), "gravado_depois": 0.32, "enxerto": 0.02}
        rel = self.conferencia(trecho, [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual(rel.itens[0]["estado"], "ok")
        self.assertIn("0.02 s de tom de sala", rel.itens[0]["detalhes"][0])


@exige_numpy
class FolgasDoPadrao(unittest.TestCase):
    def conferencia(self, trecho, fala):
        from scripts.video.montar import padrao

        parte = SimpleNamespace(pd=padrao.carregar(), trechos=[{}])
        c = SimpleNamespace(parte=parte, rel=Relatorio(), db=lambda: db_com_fala(fala))
        with mock.patch.object(bordas, "trechos_no_video", return_value=[trecho]), mock.patch.object(bordas, "trocas_de_cena", return_value=[]):
            bordas.conferir_bordas(c)
        return c.rel

    def trecho(self, internos=()):
        return {"k": 0, "num": 1, "cena": 1, "t0": 1.0, "t1": 3.0, "emenda": ".", "internos": list(internos), "continua": False}

    def test_o_padrao_pede_15_cs_depois_e_10_cs_antes(self):
        rel = self.conferencia(self.trecho(), [(1.2, 2.5), (6.0, 7.0)])
        self.assertEqual([i["nome"] for i in rel.itens], ["3 folga de 0.15 s depois da última palavra", "3 folga de 0.10 s antes da primeira palavra"])

    def test_mutante_fim_com_13_cs_passa_e_com_8_cs_reprova(self):
        self.assertEqual(self.conferencia(self.trecho(), [(1.1, 2.87), (6.0, 7.0)]).itens[0]["estado"], "ok")
        self.assertEqual(self.conferencia(self.trecho(), [(1.1, 2.92), (6.0, 7.0)]).itens[0]["estado"], "falha")

    def test_mutante_comeco_com_8_cs_passa_e_com_5_cs_reprova(self):
        self.assertEqual(self.conferencia(self.trecho(), [(1.08, 2.5), (6.0, 7.0)]).itens[1]["estado"], "ok")
        self.assertEqual(self.conferencia(self.trecho(), [(1.05, 2.5), (6.0, 7.0)]).itens[1]["estado"], "falha")

    def test_mutante_corte_de_pausa_pede_25_cs_de_silencio_com_3_de_tolerancia(self):
        interno = self.trecho([(2.0, "f")])
        passa = self.conferencia(interno, [(1.1, 1.88), (2.12, 2.5), (6.0, 7.0)])
        self.assertEqual(passa.itens[0]["estado"], "ok")
        falha = self.conferencia(interno, [(1.1, 1.92), (2.1, 2.5), (6.0, 7.0)])
        self.assertEqual(falha.itens[0]["estado"], "falha")
        self.assertIn("pedido 0.25 s", falha.itens[0]["detalhes"][0])
