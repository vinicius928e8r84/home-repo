import unittest

from scripts.video import fala


def palavras(texto, comeco=0.0, passo=0.4, duracao=0.3):
    achadas = []
    for i, p in enumerate(texto.split()):
        inicio = comeco + i * passo
        achadas.append({"inicio": inicio, "fim": inicio + duracao, "palavra": p})
    return achadas


class Normalizar(unittest.TestCase):
    def test_tira_pontuacao_caixa_e_apostrofo_curvo(self):
        self.assertEqual(fala.normalizar("Don’t,"), "don't")

    def test_algarismo_de_um_a_cinco_vira_palavra(self):
        self.assertEqual(fala.normalizar("3."), "three")


class AnuncioDeTomada(unittest.TestCase):
    def test_tira_take_e_o_numero_que_vem_depois(self):
        achadas = fala.sem_anuncio_de_tomada(palavras("Take one. But first I want to taste"))
        self.assertEqual([p["palavra"] for p in achadas], ["But", "first", "I", "want", "to", "taste"])

    def test_take_no_meio_da_frase_sem_numero_fica(self):
        achadas = fala.sem_anuncio_de_tomada(palavras("we take a look at three things"))
        self.assertEqual(len(achadas), 7)


class TempoDeFala(unittest.TestCase):
    def test_pausa_de_ate_um_segundo_conta_como_fala(self):
        seguidas = palavras("a b c d")
        self.assertAlmostEqual(fala.tempo_de_fala(seguidas), 1.5)

    def test_pausa_maior_que_um_segundo_sai_da_conta(self):
        achadas = palavras("a b") + palavras("c d", comeco=5.0)
        self.assertAlmostEqual(fala.tempo_de_fala(achadas), 0.7 + 0.7)

    def test_sem_palavras_e_zero(self):
        self.assertEqual(fala.tempo_de_fala([]), 0)


class Recomecos(unittest.TestCase):
    def test_bigrama_repetido_em_ate_dez_palavras_e_um_recomeco(self):
        achados = fala.recomecos(palavras("But first but first I want to taste something"))
        self.assertEqual(len(achados), 1)
        self.assertEqual(achados[0][1], "but first")

    def test_gagueira_seguida_conta_uma_vez_so(self):
        self.assertEqual(len(fala.recomecos(palavras("we need we need we need to go now"))), 1)

    def test_bigrama_so_de_palavras_funcionais_longe_nao_conta(self):
        achados = fala.recomecos(palavras("it is red and green and blue and it is done"))
        self.assertEqual(achados, [])

    def test_repeticao_depois_da_janela_nao_conta(self):
        texto = "deep module " + "um dois tres quatro cinco seis sete oito nove dez onze " + "deep module"
        self.assertEqual(fala.recomecos(palavras(texto)), [])

    def test_texto_sem_repeticao_nao_tem_recomeco(self):
        self.assertEqual(fala.recomecos(palavras("this is a real warm loaf")), [])

    def test_o_tempo_vem_da_repeticao_nao_da_primeira_vez(self):
        achados = fala.recomecos(palavras("go home go home now"))
        self.assertEqual(achados[0][0], 0.8)


class Pausas(unittest.TestCase):
    def test_conta_pausas_de_meio_segundo_e_silencios_de_trinta(self):
        achadas = palavras("a b") + palavras("c", comeco=1.5) + palavras("d", comeco=40.0)
        self.assertEqual(fala.contar_pausas([achadas]), {"pausas_05": 2, "silencios_30": 1})

    def test_pausa_nao_atravessa_o_limite_de_uma_gravacao(self):
        grupos = [palavras("a b"), palavras("c d", comeco=100.0)]
        self.assertEqual(fala.contar_pausas(grupos), {"pausas_05": 0, "silencios_30": 0})


class Clareza(unittest.TestCase):
    def test_parte_das_palavras_com_certeza_abaixo_de_cinquenta(self):
        achadas = [{"certeza": c} for c in (0.99, 0.4, 0.8, 0.49)]
        self.assertEqual(fala.clareza_pct(achadas), 50.0)

    def test_sem_certeza_nao_inventa(self):
        self.assertIsNone(fala.clareza_pct([{"palavra": "x"}]))


class MedidasDeFala(unittest.TestCase):
    def test_ppm_e_recomecos_por_minuto_de_fala(self):
        achadas = palavras("but first but first I want to taste you this thing now", passo=0.3, duracao=0.3)
        medidas = fala.medidas_de_fala([achadas])
        self.assertEqual(medidas["palavras"], 12)
        self.assertEqual(medidas["fala_s"], 3.6)
        self.assertEqual(medidas["ppm"], 200)
        self.assertEqual(medidas["recomecos_n"], 1)
        self.assertEqual(medidas["recomecos"], 16.7)

    def test_trecho_limpo_e_o_pedaco_sem_recomeco(self):
        achadas = palavras("one two three four five") + palavras("go go go go", comeco=10.0)
        medidas = fala.medidas_de_fala([achadas])
        self.assertEqual((medidas["limpo_max"], medidas["limpo_mediana"]), (5, 5))


if __name__ == "__main__":
    unittest.main()
