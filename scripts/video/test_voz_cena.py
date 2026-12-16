import unittest

from scripts.video import voz_cena


class TesteDaConversa(unittest.TestCase):
    def test_cena_com_pergunta_e_you_passa(self):
        self.assertEqual(voz_cena.conversa_da_cena("c1", ["Do you see it?", "It's real."]), [])

    def test_cena_sem_pergunta_reprova(self):
        achados = voz_cena.conversa_da_cena("c1", ["You see it.", "It's real."])
        self.assertEqual([(a.onde, a.regra) for a in achados], [("c1", "conversa")])
        self.assertIn("pergunta", achados[0].detalhe)

    def test_cena_sem_you_reprova_e_your_conta(self):
        self.assertIn("you", voz_cena.conversa_da_cena("c1", ["Is it real?"])[0].detalhe)
        self.assertEqual(voz_cena.conversa_da_cena("c1", ["Is it your repo?"]), [])
        self.assertEqual(voz_cena.conversa_da_cena("c1", ["Is it you're?"]), [])
        self.assertEqual(len(voz_cena.conversa_da_cena("c1", ["Is this youthful?"])), 1)


class TesteDaTela(unittest.TestCase):
    def test_uma_tela_em_qualquer_nivel_basta(self):
        self.assertEqual(voz_cena.tela_da_frase("c1-p1", "Hi.", (None, "", "terminal")), [])

    def test_sem_nenhuma_tela_e_trava(self):
        achado = voz_cena.tela_da_frase("c1-p1", "Hi.", (None, "  ", 3))[0]
        self.assertEqual((achado.onde, achado.regra), ("c1-p1", "tela"))


class TesteDaDuracao(unittest.TestCase):
    def test_estimativa_a_165_e_a_150_palavras_por_minuto(self):
        self.assertEqual(voz_cena.duracao_estimada(1650), (10.0, 11.0))

    def test_dentro_da_meta_passa_e_as_bordas_valem(self):
        self.assertEqual(voz_cena.duracao_fora_da_meta((10.0, 11.0), (10.0, 11.0)), [])

    def test_fora_da_meta_reprova_por_cima_e_por_baixo(self):
        self.assertEqual(len(voz_cena.duracao_fora_da_meta((10.0, 11.0), (6, 7))), 1)
        self.assertEqual(len(voz_cena.duracao_fora_da_meta((10.0, 11.0), (10.5, 12))), 1)
        self.assertEqual(len(voz_cena.duracao_fora_da_meta((10.0, 11.0), (9, 10.9))), 1)


if __name__ == "__main__":
    unittest.main()
