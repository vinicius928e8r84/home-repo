import unittest

from scripts.video import voz_texto


def regras(achados):
    return [a.regra for a in achados]


class TesteDasRegrasAntigas(unittest.TestCase):
    def test_nunca_diria_acha_a_expressao_inteira_e_nao_o_pedaco_de_outra_palavra(self):
        self.assertEqual(regras(voz_texto.nunca_diria("c1-p1", "We leverage the fleet.")), ["nunca-diria", "nunca-diria"])
        self.assertEqual(voz_texto.nunca_diria("c1-p1", "The workers are crewed."), [])

    def test_nunca_diria_diz_qual_foi(self):
        achado = voz_texto.nunca_diria("c2-p3", "Hey, look at this.")[0]
        self.assertEqual((achado.onde, achado.detalhe), ("c2-p3", "nunca diria 'hey'"))

    def test_nunca_diria_nao_acusa_palavra_que_so_termina_ou_comeca_igual(self):
        self.assertEqual(voz_texto.nunca_diria("c1-p1", "The screw is loose."), [])
        self.assertEqual(voz_texto.nunca_diria("c1-p1", "A crewman helped."), [])
        self.assertEqual(regras(voz_texto.nunca_diria("c1-p1", "The crew helped.")), ["nunca-diria"])

    def test_sinais_e_emoji(self):
        self.assertEqual(regras(voz_texto.sinais("c1-p1", "Look (here); wow! 🙂")), ["sinal", "sinal", "sinal", "sinal", "emoji"])
        self.assertEqual(voz_texto.sinais("c1-p1", "Look here, it works."), [])

    def test_ponto_sem_nenhum_conectivo_reprova(self):
        self.assertEqual(regras(voz_texto.sem_conectivo("c1-p1", "Look here. Run it.")), ["conectivo"])
        self.assertEqual(voz_texto.sem_conectivo("c1-p1", "Look here, so run it."), [])

    def test_frase_telegrafica_so_sem_conectivo_e_ate_quatro_palavras(self):
        self.assertEqual(regras(voz_texto.telegrafica("c1-p1", "Run it now please.")), [])
        self.assertEqual(regras(voz_texto.telegrafica("c1-p1", "Run it fast.")), ["telegrafica"])
        self.assertEqual(regras(voz_texto.telegrafica("c1-p1", "Run it very fast.")), ["telegrafica"])
        self.assertEqual(voz_texto.telegrafica("c1-p1", "Read this file very slowly."), [])
        self.assertEqual(voz_texto.telegrafica("c1-p1", "Run it very fast, please."), [])
        self.assertEqual(voz_texto.telegrafica("c1-p1", "So run it."), [])
        self.assertEqual(voz_texto.telegrafica("c1-p1", "Run it all the time."), [])

    def test_folego_conta_o_pedaco_entre_pontuacao_ou_conectivo(self):
        quinze = " ".join(["word"] * 15)
        quatorze = " ".join(["word"] * 14)
        treze = " ".join(["word"] * 13)
        self.assertEqual(regras(voz_texto.folego("c1-p1", quinze + ".")), ["folego"])
        self.assertEqual(voz_texto.folego("c1-p1", quatorze + ", and " + treze + "."), [])
        self.assertEqual(voz_texto.pedacos_de_folego("a b, c d e."), [(2, "a b"), (3, "c d e"), (0, "")])

    def test_lista_falada_sao_duas_frases_curtas_seguidas(self):
        self.assertEqual(regras(voz_texto.lista_falada("c1-p1", ["Run it.", "Fix it.", "A longer sentence here, okay."])), ["lista-falada"])
        self.assertEqual(voz_texto.lista_falada("c1-p1", ["Run it.", "A longer sentence here, okay.", "Fix it."]), [])


class TesteDasRegrasDeConversa(unittest.TestCase):
    def test_forma_negativa_sem_contracao_reprova_ate_no_fim_da_frase(self):
        achados = voz_texto.contracao("c1-p1", "It does not work, and I do not know why.")
        self.assertEqual([a.detalhe.split(":")[0] for a in achados], ["'does not' sem contração, diga 'doesn't'", "'do not' sem contração, diga 'don't'"])
        self.assertEqual(len(voz_texto.contracao("c1-p1", "I know you can not.")), 1)

    def test_cannot_vira_cant(self):
        self.assertIn("diga 'can't'", voz_texto.contracao("c1-p1", "You cannot test it.")[0].detalhe)

    def test_pronome_sujeito_sem_contracao_reprova(self):
        self.assertEqual(len(voz_texto.contracao("c1-p1", "Then I will run it and you are done.")), 2)

    def test_forma_com_contracao_passa(self):
        self.assertEqual(voz_texto.contracao("c1-p1", "I'll run it, you're done, and it doesn't break."), [])

    def test_that_is_no_comeco_da_oracao_reprova(self):
        self.assertEqual(len(voz_texto.contracao("c1-p1", "That is the button.")), 1)
        self.assertEqual(len(voz_texto.contracao("c1-p1", "We guess, and that is when slop is born.")), 1)
        self.assertEqual(len(voz_texto.contracao("c1-p1", "So there is one more thing.")), 1)

    def test_it_is_ou_here_is_no_meio_da_oracao_nao_reprova(self):
        self.assertEqual(voz_texto.contracao("c1-p1", "This one right here is red."), [])
        self.assertEqual(voz_texto.contracao("c1-p1", "The bad thing about it is this."), [])

    def test_forma_afirmativa_no_fim_da_oracao_nao_pode_contrair(self):
        self.assertEqual(voz_texto.contracao("c1-p1", "Is it real? Yes, it is."), [])
        self.assertEqual(voz_texto.contracao("c1-p1", "And I think you are, okay."), [])

    def test_cara_de_apresentacao_acusa_a_expressao_e_nao_a_fala_normal(self):
        achado = voz_texto.apresentacao("c1-p1", "In order to win, we run it.")[0]
        self.assertEqual((achado.regra, "'in order to'" in achado.detalhe), ("apresentacao", True))
        self.assertEqual(voz_texto.apresentacao("c1-p1", "You see these orange files? That's a report button."), [])
        self.assertEqual(voz_texto.apresentacao("c1-p1", "The thusly typed thing."), [])

    def test_frase_longa_passa_com_25_palavras_e_reprova_com_26(self):
        self.assertEqual(voz_texto.frase_longa("c1-p1", " ".join(["word"] * 25)), [])
        achado = voz_texto.frase_longa("c1-p1", " ".join(["word"] * 26))[0]
        self.assertEqual(achado.regra, "frase-longa")
        self.assertIn("26 palavras", achado.detalhe)


if __name__ == "__main__":
    unittest.main()
