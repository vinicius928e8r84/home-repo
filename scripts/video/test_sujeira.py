import unittest
from unittest import mock

from scripts.video import sujeira

TEXTO = "wrong things, build the right things. The question of the time is what to build."


def palavras(texto, passo=0.3, inicio=0.0):
    return [{"s": inicio + i * passo, "e": inicio + (i + 1) * passo, "w": w} for i, w in enumerate(texto.split())]


def tipos(achados):
    return [(a["tipo"], a["texto"]) for a in sujeira.duros(achados)]


class DeteccaoDeSujeira(unittest.TestCase):
    def test_o_take_limpo_nao_acusa_nada(self):
        self.assertEqual(sujeira.achar(palavras(TEXTO), TEXTO), [])

    def test_caso_what_to_build_acusa_o_falso_comeco_com_a_minutagem(self):
        ouvido = palavras("wrong things build the right things is that the the question of the time is what to build")
        achados = sujeira.duros(sujeira.achar(ouvido, TEXTO))
        self.assertEqual([(a["tipo"], a["texto"]) for a in achados], [("falso começo", "is that the")])
        self.assertAlmostEqual(achados[0]["s"], 6 * 0.3)
        self.assertAlmostEqual(achados[0]["e"], 9 * 0.3)

    def test_palavra_repetida_dentro_do_trecho(self):
        achados = sujeira.achar(palavras("the the question of the time"), "The question of the time")
        self.assertEqual(tipos(achados), [("palavra repetida", "the")])

    def test_repeticao_que_o_texto_tem_nao_e_sujeira(self):
        self.assertEqual(sujeira.achar(palavras("it was very very good"), "It was very very good"), [])

    def test_palavra_faltando_e_dita_com_a_minutagem(self):
        achados = sujeira.achar(palavras("is that question"), "is that the question")
        self.assertEqual(tipos(achados), [("faltando", "the")])
        self.assertAlmostEqual(achados[0]["s"], 0.6)

    def test_recorte_que_tira_as_duas_reprova_e_o_que_deixa_uma_passa(self):
        self.assertEqual(sujeira.achar(palavras("the question"), "The question"), [])
        self.assertEqual(tipos(sujeira.achar(palavras("is that question"), "the question")), [("fora do texto", "is that")])

    def test_palavra_fora_do_texto_no_meio(self):
        achados = sujeira.achar(palavras("so I think we should go"), "so we should go")
        self.assertEqual(tipos(achados), [("fora do texto", "I think")])

    def test_palavra_em_trecho_recortado_nao_conta(self):
        ouvido = palavras("is that the the question")
        self.assertEqual(sujeira.achar(ouvido, "the question", cortes=[(0.0, 0.9)]), [])

    def test_uma_palavra_ouvida_diferente_so_avisa(self):
        achados = sujeira.achar(palavras("it learned a lot"), "it learns a lot")
        self.assertEqual(sujeira.duros(achados), [])

    def test_mutante_desligar_a_deteccao_de_repeticao_deixa_o_take_sujo_passar(self):
        ouvido = palavras("the the question of the time")
        self.assertEqual(tipos(sujeira.achar(ouvido, "The question of the time")), [("palavra repetida", "the")])
        with mock.patch.object(sujeira, "repetidas", return_value=set()):
            self.assertEqual(tipos(sujeira.achar(ouvido, "The question of the time")), [("fora do texto", "the")])
        self.assertEqual(tipos(sujeira.achar(palavras("is that the the question"), "The question")), [("falso começo", "is that the")])
