import unittest

from scripts.video import roteiro_repete
from scripts.video.roteiro_cenas import Cena, Ponto

EXPLICACAO = "Deleting the module shows whether the complexity disappears or returns inside every single caller."


def cena(numero, *textos, fecho=False):
    return Cena(numero, "Cena", fecho, tuple(Ponto(f"c{numero}-p{n}", (t,)) for n, t in enumerate(textos, 1)))


class ExplicacaoRepetida(unittest.TestCase):
    def test_pontos_diferentes_passam(self):
        cenas = [cena(1, EXPLICACAO), cena(2, "Every sentence I save goes into a locked file before the popup opens.")]
        self.assertEqual(roteiro_repete.repetidos(cenas), [])

    def test_mutante_duplicar_a_explicacao_em_outra_cena_reprova_e_diz_os_dois_pontos(self):
        cenas = [cena(1, EXPLICACAO), cena(2, "Look.", EXPLICACAO)]
        achado = roteiro_repete.repetidos(cenas)[0]
        reescrita = "So, deleting the module shows if the complexity disappears or returns inside every single caller, okay."
        self.assertEqual(roteiro_repete.repetidos([cena(1, EXPLICACAO), cena(2, reescrita)])[0].regra, "roteiro-repetido")
        self.assertEqual(roteiro_repete.trios_do_texto(["Delete the module, and see the complexity."]), roteiro_repete.trios_do_texto(["Delete this module, then see that complexity."]))
        self.assertEqual((achado.onde, achado.regra), ("c2-p2", "roteiro-repetido"))
        self.assertIn("c1-p1 (cena 1)", achado.detalhe)
        self.assertIn("100%", achado.detalhe)
        self.caso_limites_e_pontos_que_contam()

    def caso_limites_e_pontos_que_contam(self):
        dados = {"trios_minimos_do_ponto": 3, "repeticao_acima_de": 1.0}
        duas = [cena(1, EXPLICACAO), cena(2, EXPLICACAO)]
        self.assertEqual(roteiro_repete.repetidos(duas, dados), [])
        self.assertEqual(roteiro_repete.repetidos(duas, {**dados, "trios_minimos_do_ponto": 99}), [])
        self.assertEqual(len(roteiro_repete.repetidos(duas, {**dados, "repeticao_acima_de": 0.9})), 1)
        self.assertEqual(roteiro_repete.repetidos([cena(1, EXPLICACAO, EXPLICACAO)]), [])
        self.assertEqual(roteiro_repete.repetidos([cena(1, EXPLICACAO), cena(2, EXPLICACAO, fecho=True)]), [])
        self.assertEqual(roteiro_repete.repetidos([cena(1, "Delete the module."), cena(2, "Delete the module.")]), [])
        longo = EXPLICACAO + " Then the second file reads another long configuration, and the worker writes everything into a separate report."
        achado = roteiro_repete.repetidos([cena(1, EXPLICACAO), cena(2, longo)])[0]
        self.assertIn("100%", achado.detalhe)
        self.assertEqual(roteiro_repete.repetidos([cena(1, longo), cena(2, EXPLICACAO)])[0].regra, "roteiro-repetido")

    def test_mutante_reescrever_a_mesma_explicacao_com_outras_palavras_de_ligacao_reprova(self):
        reescrita = "So, deleting the module shows if the complexity disappears or returns inside every single caller, okay."
        self.assertEqual(roteiro_repete.repetidos([cena(1, EXPLICACAO), cena(2, reescrita)])[0].regra, "roteiro-repetido")

    def test_repeticao_dentro_da_mesma_cena_nao_conta(self):
        self.assertEqual(roteiro_repete.repetidos([cena(1, EXPLICACAO, EXPLICACAO)]), [])

    def test_o_fecho_da_parte_repete_sem_acusar(self):
        cenas = [cena(1, EXPLICACAO), cena(2, EXPLICACAO, fecho=True)]
        self.assertEqual(roteiro_repete.repetidos(cenas), [])

    def test_ponto_curto_demais_nao_acusa(self):
        self.assertEqual(roteiro_repete.repetidos([cena(1, "Delete the module."), cena(2, "Delete the module.")]), [])

    def test_o_limite_vem_do_arquivo_e_o_exato_nao_acusa(self):
        cenas = [cena(1, EXPLICACAO), cena(2, EXPLICACAO)]
        dados = {"trios_minimos_do_ponto": 3, "repeticao_acima_de": 1.0}
        self.assertEqual(roteiro_repete.repetidos(cenas, dados), [])
        self.assertEqual(len(roteiro_repete.repetidos(cenas, {**dados, "repeticao_acima_de": 0.99})), 1)


class UmVideoSo(unittest.TestCase):
    def achados(self, texto):
        return roteiro_repete.falas_em_partes([cena(1, texto)])

    def test_mutante_part_two_reprova_com_a_frase_e_o_ponto(self):
        achado = self.achados("Now, in part two, we build it.")[0]
        self.assertEqual((achado.onde, achado.regra), ("c1-p1", "um-video-so"))
        self.assertEqual(self.achados("Run the counterpart two times."), [])
        self.assertIn("'part two'", achado.detalhe)
        self.assertIn("Now, in part two, we build it.", achado.detalhe)
        self.caso_maiuscula_borda_e_lista_do_arquivo()

    def caso_maiuscula_borda_e_lista_do_arquivo(self):
        self.assertEqual([a.regra for a in self.achados("Part two is next.")], ["um-video-so"])
        self.assertEqual([a.regra for a in self.achados("See PART TWO.")], ["um-video-so"])
        self.assertEqual(self.achados("The part twofold way."), [])
        outro = {"partes": ["episode nine"]}
        self.assertEqual(roteiro_repete.falas_em_partes([cena(1, "Now part two.")], outro), [])
        self.assertEqual([a.regra for a in roteiro_repete.falas_em_partes([cena(1, "See Episode Nine.")], outro)], ["um-video-so"])

    def test_outras_formas_de_citar_partes_reprovam(self):
        for texto in ("This is Part 1.", "See the next video.", "In the next part we go.", "The second part is harder."):
            self.assertEqual([a.regra for a in self.achados(texto)], ["um-video-so"], texto)

    def test_fala_normal_nao_acusa(self):
        for texto in ("This part of the file is slow.", "It is a video of the part we know.", "We apart them."):
            self.assertEqual(self.achados(texto), [], texto)

    def test_o_fecho_tambem_nao_pode_citar_partes(self):
        achados = roteiro_repete.falas_em_partes([cena(1, "So that was it.", fecho=True), cena(2, "See part two.", fecho=True)])
        self.assertEqual([a.onde for a in achados], ["c2-p1"])


if __name__ == "__main__":
    unittest.main()
