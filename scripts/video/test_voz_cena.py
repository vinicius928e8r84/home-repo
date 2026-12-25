import unittest

from scripts.video import voz, voz_cena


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


class TesteDaEscritaPicada(unittest.TestCase):
    MARCADO = "See this kettle? The cord goes straight into the wall. No plug. No socket."
    LIGADA = "Now I think the kettle is broken, so I can't take it to my desk because the cord is in the wall."

    def test_mutante_trecho_que_o_dono_marcou_avisa_mesmo_vindo_num_texto_so(self):
        achados = voz_cena.picada("c1", [self.MARCADO, self.LIGADA])
        self.assertEqual([(a.onde, a.regra) for a in achados], [("c1", "picada")])
        self.assertIn("80%", achados[0].detalhe)
        self.assertIn("See this kettle?", achados[0].detalhe)

    def test_frase_ligada_quebra_a_sequencia_e_duas_curtas_nao_contam(self):
        self.assertEqual(voz_cena.picada("c1", ["No plug. No socket.", self.LIGADA, "No plug. No socket."]), [])

    def test_ate_o_teto_da_cena_passa(self):
        tres = ["No plug. No socket. No cord."]
        self.assertEqual(voz_cena.picada("c1", tres + [self.LIGADA] * 7), [])
        self.assertEqual(len(voz_cena.picada("c1", tres + [self.LIGADA] * 6)), 1)

    def test_frase_de_oito_palavras_conta_e_de_nove_nao(self):
        self.assertEqual(len(voz_cena.picada("c1", ["One two three four five six seven eight."] * 3)), 1)
        self.assertEqual(voz_cena.picada("c1", ["One two three four five six seven eight nine."] * 3), [])

    def test_cena_vazia_passa(self):
        self.assertEqual(voz_cena.picada("c1", []), [])

    def test_o_voz_mostra_o_aviso_no_roteiro_e_no_mapa_sem_reprovar(self):
        roteiro = {"cenas": {"1": {"nome": "The kettle", "falas": [{"texto": self.MARCADO}]}}}
        mapa = [{"cena": 1, "titulo": "The kettle", "tela": "map", "pontos": [{"modelo": [self.MARCADO], "ponte": None}]}]
        for resultado in (voz.conferir_roteiro(roteiro), voz.conferir(mapa)):
            self.assertIn("picada", [a.regra for a in resultado.experimentais])
            self.assertNotIn("picada", [a.regra for a in resultado.achados])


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
