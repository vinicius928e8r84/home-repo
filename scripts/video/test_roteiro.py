import unittest

from scripts.video import roteiro


def formas(texto):
    return roteiro.formas_do_texto(texto)


class Categoria(unittest.TestCase):
    def test_cada_troca_cai_numa_categoria(self):
        casos = {
            ("lib", "lip"): "consoante_final",
            ("slop", "slot"): "consoante_final",
            ("callers", "colors"): "vogal",
            ("guess", "gas"): "vogal",
            ("files", "file"): "terminacao",
            ("changed", "change"): "terminacao",
            ("seam", "sin"): "outra",
            ("real", "actually"): "outra",
        }
        for (previsto, dito), esperada in casos.items():
            self.assertEqual(roteiro.categoria_da_troca(previsto, dito), esperada, (previsto, dito))

    def test_radical_curto_demais_nao_vira_terminacao(self):
        self.assertEqual(roteiro.categoria_da_troca("red", "re"), "consoante_final")


class Trocas(unittest.TestCase):
    def test_conta_so_a_palavra_trocada_pelo_alinhamento_e_separa_por_categoria(self):
        previsto = formas("See the callers of this lib and the files")
        dito = formas("See the colors of this lip and the file")
        achadas = roteiro.trocas(previsto, [dito])
        self.assertEqual(achadas["n"], 3)
        self.assertEqual(achadas["por_mil"], 333.3)
        self.assertEqual(achadas["vogal"], [{"roteiro": "callers", "dito": "colors"}])
        self.assertEqual(achadas["consoante_final"], [{"roteiro": "lib", "dito": "lip"}])
        self.assertEqual(achadas["terminacao"], [{"roteiro": "files", "dito": "file"}])
        self.assertEqual(achadas["outra"], [])

    def test_palavra_que_ficou_de_fora_ou_a_mais_nao_e_troca(self):
        achadas = roteiro.trocas(formas("one two three four"), [formas("one two um three")])
        self.assertEqual(achadas["n"], 0)
        self.assertEqual(achadas["por_mil"], 0.0)

    def test_frase_reescrita_em_varias_palavras_nao_e_troca(self):
        achadas = roteiro.trocas(formas("it is quite good here"), [formas("it was very nice here")])
        self.assertEqual(achadas["n"], 0)

    def test_gravacao_so_de_um_pedaco_do_roteiro_nao_gera_troca(self):
        achadas = roteiro.trocas(formas("a b c d e f g h"), [formas("d e f")])
        self.assertEqual(achadas["n"], 0)


    def test_uma_palavra_do_roteiro_dita_como_duas_nao_e_troca_e_o_termo_mostra_as_duas(self):
        previsto, dito = formas("open the codebase now"), formas("open the code base now")
        self.assertEqual(roteiro.trocas(previsto, [dito])["n"], 0)
        self.assertEqual(roteiro.termos(previsto, [dito], ["codebase"]), {"codebase": "code base"})

    def test_sem_nenhuma_palavra_dita_o_por_mil_sai_nulo(self):
        achadas = roteiro.trocas(formas("one two"), [])
        self.assertEqual((achadas["por_mil"], achadas["n"]), (None, 0))


class TrocasComVariasTomadas(unittest.TestCase):
    PREVISTO = formas("See the callers of this lib and the files in the repo now")

    def test_duas_tomadas_iguais_dao_o_mesmo_por_mil_de_uma(self):
        tomada = formas("See the colors of this lib and the files in the repo now")
        uma = roteiro.trocas(self.PREVISTO, [tomada])
        duas = roteiro.trocas(self.PREVISTO, [tomada, tomada])
        self.assertEqual(duas["por_mil"], uma["por_mil"])
        self.assertEqual((uma["n"], duas["n"]), (1, 2))

    def test_tomadas_diferentes_somam_as_trocas_e_as_palavras_ditas(self):
        a = formas("See the colors of this lib and the files in the repo now")
        b = formas("See the callers of this lip and the file in the repo now")
        achadas = roteiro.trocas(self.PREVISTO, [a, b])
        self.assertEqual(achadas["n"], 3)
        self.assertEqual(achadas["por_mil"], round(1000 * 3 / (len(a) + len(b)), 1))

    def test_tomada_so_com_um_pedaco_nao_atrapalha_a_outra(self):
        inteira = formas("See the colors of this lib and the files in the repo now")
        achadas = roteiro.trocas(self.PREVISTO, [inteira, formas("in the repo now")])
        self.assertEqual(achadas["n"], 1)


class Termos(unittest.TestCase):
    def test_diz_o_que_a_maquina_escreveu_para_cada_termo(self):
        previsto = formas("See the callers of this lib and the deletion test")
        dito = formas("See the colors of this lib and the deletion test")
        achados = roteiro.termos(previsto, [dito], ["callers", "lib", "deletion test"])
        self.assertEqual(achados, {"callers": "colors", "lib": "lib", "deletion test": "deletion test"})

    def test_termo_que_nao_foi_dito_sai_nulo(self):
        achados = roteiro.termos(formas("a b callers c d"), [formas("a b d")], ["callers"])
        self.assertEqual(achados, {"callers": None})

    def test_termo_fora_do_roteiro_e_erro_com_o_nome_dele(self):
        with self.assertRaisesRegex(ValueError, "'seam' não aparece no roteiro"):
            roteiro.termos(formas("a b c"), [formas("a b c")], ["seam"])

    def test_termo_dito_em_so_uma_das_tomadas_vale_o_da_que_disse(self):
        previsto = formas("a callers b")
        achados = roteiro.termos(previsto, [formas("a b"), formas("a colors b")], ["callers"])
        self.assertEqual(achados, {"callers": "colors"})

    def test_termo_repetido_vale_a_primeira_vez_que_foi_dita(self):
        previsto = formas("callers x y callers")
        dito = formas("x y colors")
        self.assertEqual(roteiro.termos(previsto, [dito], ["callers"]), {"callers": "colors"})


if __name__ == "__main__":
    unittest.main()
