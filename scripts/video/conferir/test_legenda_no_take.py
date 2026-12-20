import unittest
import unittest.mock
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import legenda_no_take
    from scripts.video.conferir.base import Relatorio

FPS = 30


def fonte(sons):
    db = np.full(2000, -80.0)
    for a, b in sons:
        db[int(a * 100):int(b * 100)] = -20.0
    return SimpleNamespace(db=db, limiar=-50.0)


def parte(palavras, f0, n, tempo=0.0):
    trecho = {"i": 0, "fonte": "f"}
    P = SimpleNamespace(pd=SimpleNamespace(quadro=SimpleNamespace(fps=FPS)), trechos=[trecho], fontes={"f": fonte([(p[1], p[2]) for p in palavras])})
    P.palavras_do = lambda t: [{"w": w, "s": s, "e": e} for w, s, e in palavras]
    return P, [{"k": 0, "f0": f0, "n": n, "t": tempo}]


@exige_numpy
class SomMantido(unittest.TestCase):
    def test_palavra_inteira_dentro_do_corte(self):
        self.assertEqual(legenda_no_take.som_mantido(fonte([(1.0, 1.5)]), 1.0, 1.5, [(0.5, 2.0)]), (0.5, 1.0))

    def test_palavra_fora_do_corte_mantem_zero(self):
        self.assertEqual(legenda_no_take.som_mantido(fonte([(1.0, 1.5)]), 1.0, 1.5, [(2.0, 3.0)]), (0.5, 0.0))

    def test_palavra_sem_som_no_take_nao_conta(self):
        self.assertEqual(legenda_no_take.som_mantido(fonte([]), 1.0, 1.5, []), (0.0, 1.0))

    def test_corte_no_meio_mantem_a_metade(self):
        _, fracao = legenda_no_take.som_mantido(fonte([(1.0, 2.0)]), 1.0, 2.0, [(0.0, 1.5)])
        self.assertAlmostEqual(fracao, 0.5)


@exige_numpy
class PalavrasSemSom(unittest.TestCase):
    def achar(self, palavras, f0, n):
        P, segs = parte(palavras, f0, n)
        with unittest.mock.patch.object(legenda_no_take, "saida", lambda _, t: t):
            return legenda_no_take.palavras_sem_som(P, segs)

    def test_palavra_cujo_som_foi_cortado_reprova(self):
        achados = self.achar([("great", 1.0, 1.5), ("questions", 2.0, 2.6)], 24, 36)
        self.assertEqual(len(achados), 1)
        self.assertIn("“questions”", achados[0])

    def test_nome_proprio_ou_numero_dentro_do_corte_passa(self):
        self.assertEqual(self.achar([("Poteto,", 1.0, 1.5), ("200?", 1.6, 2.0)], 24, 60), [])

    def test_palavra_com_pedaco_do_som_dentro_passa(self):
        self.assertEqual(self.achar([("matter.", 1.0, 2.0)], 24, 24), [])

    def test_palavra_com_menos_de_15_por_cento_dentro_reprova(self):
        self.assertEqual(len(self.achar([("matter.", 1.0, 2.0)], 24, 4)), 1)

    def test_o_check_registra_a_trava_com_o_nome_da_legenda(self):
        P, segs = parte([("a", 1.0, 1.5)], 60, 30)
        c = SimpleNamespace(parte=P, rel=Relatorio())
        with unittest.mock.patch.object(legenda_no_take, "plano", return_value=(segs, None)), unittest.mock.patch.object(legenda_no_take, "saida", lambda _, t: t):
            legenda_no_take.conferir_legenda_no_take(c)
        self.assertEqual({i["nome"]: i["estado"] for i in c.rel.itens}[legenda_no_take.NOME], "falha")


@exige_numpy
class Bordas(unittest.TestCase):
    def test_som_no_limiar_conta_e_inicio_do_corte_conta(self):
        db = np.full(2000, -50.0)
        self.assertEqual(legenda_no_take.som_mantido(SimpleNamespace(db=db, limiar=-50.0), 1.0, 1.1, [(1.0, 2.0)]), (0.1, 1.0))
        self.assertEqual(legenda_no_take.som_mantido(SimpleNamespace(db=db, limiar=-50.0), 1.0, 1.1, [(1.05, 2.0)])[1], 0.5)

    def test_palavra_de_duracao_zero_ainda_olha_uma_amostra(self):
        self.assertEqual(legenda_no_take.som_mantido(fonte([(1.0, 2.0)]), 1.0, 1.0, []), (0.01, 0.0))

    def achar(self, palavras, f0, n):
        P, segs = parte(palavras, f0, n)
        with unittest.mock.patch.object(legenda_no_take, "saida", lambda _, t: t):
            return legenda_no_take.palavras_sem_som(P, segs)

    def test_som_de_um_decimo_ja_conta_e_15_por_cento_ainda_passa(self):
        self.assertEqual(len(self.achar([("a", 1.0, 1.1)], 24, 0)), 1)
        self.assertEqual(self.achar([("a", 0.0, 2.0)], 0, 9), [])
        self.assertEqual(len(self.achar([("a", 0.0, 2.0)], 0, 8)), 1)

    def test_o_tempo_dito_e_o_do_inicio_da_palavra(self):
        P, segs = parte([("a", 0.05, 2.0)], 0, 3, tempo=10.0)
        with unittest.mock.patch.object(legenda_no_take, "saida", lambda _, t: t):
            achados = legenda_no_take.palavras_sem_som(P, segs)
        self.assertIn("00:10.05", achados[0])
