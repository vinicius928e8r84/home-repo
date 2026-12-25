import unittest

from scripts.video import prosodia_alinhar as alinhar
from scripts.video import roteiro


def ditas(texto, comeco=0.0):
    return [
        {"palavra": palavra, "inicio": comeco + i * 0.3, "fim": comeco + i * 0.3 + 0.25}
        for i, palavra in enumerate(texto.split())
    ]


FRASE = roteiro.formas_do_texto("The bakers are the people who knead it.")


class Casar(unittest.TestCase):
    def test_frase_dita_inteira_casa_palavra_por_palavra(self):
        casada = alinhar.casar(FRASE, ditas("the bakers are the people who knead it"))
        self.assertEqual((casada.achado, casada.posicoes), (1.0, list(range(8))))

    def test_so_a_frase_do_mapa_entra_no_meio_da_fala_corrida(self):
        fala = ditas("okay so the bakers are the people who knead it and that is all")
        casada = alinhar.casar(FRASE, fala)
        self.assertEqual([p["palavra"] for p in casada.palavras][0::7], ["the", "it"])
        self.assertEqual(len(casada.palavras), 8)

    def test_recomeco_fica_com_a_tentativa_inteira(self):
        casada = alinhar.casar(FRASE, ditas("the bakers are the the bakers are the people who knead it"))
        self.assertAlmostEqual(casada.palavras[0]["inicio"], 4 * 0.3)
        self.assertEqual(len(casada.palavras), 8)

    def test_duas_tentativas_inteiras_ficam_com_a_ultima(self):
        fala = ditas("the bakers are the people who knead it so the bakers are the people who knead it")
        casada = alinhar.casar(FRASE, fala)
        self.assertEqual(casada.palavras[0], fala[9])

    def test_frase_que_nao_foi_dita_nao_casa(self):
        self.assertIsNone(alinhar.casar(FRASE, ditas("deleting a shallow module is easy")))

    def test_frase_dita_pela_metade_nao_casa(self):
        self.assertIsNone(alinhar.casar(FRASE, ditas("the bakers are the")))

    def test_palavra_trocada_ainda_tem_posicao_e_palavra_a_mais_nao(self):
        casada = alinhar.casar(FRASE, ditas("the colors are the uh people who knead it"))
        self.assertEqual(casada.posicoes, [0, 1, 2, 3, 5, 6, 7, 8])
        self.assertEqual(casada.palavras[4]["palavra"], "uh")

    def test_palavra_sumida_fica_sem_posicao(self):
        casada = alinhar.casar(FRASE, ditas("the bakers are the people knead it"))
        self.assertEqual(casada.posicoes[5], None)

    def test_sem_fala_nao_casa(self):
        self.assertIsNone(alinhar.casar(FRASE, []))


if __name__ == "__main__":
    unittest.main()
