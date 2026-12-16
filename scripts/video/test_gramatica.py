import unittest

from scripts.video import gramatica


def grupo(texto):
    return [{"inicio": i, "fim": i + 0.5, "palavra": p} for i, p in enumerate(texto.split())]


class ContarErros(unittest.TestCase):
    def test_acha_cada_erro_conhecido(self):
        casos = {
            "the files has changed": "plural + has/is",
            "it was done by agent today": "by agent sem artigo",
            "the agent read the file": "3a pessoa sem s",
            "people thinks so": "-s em sujeito plural",
            "I wrote a interface": "a/an trocado",
            "every PR be reviewed": "every pr be sem to",
            "we can't wait": "can't/cannot",
        }
        for texto, regra in casos.items():
            contagem = gramatica.contar([grupo(texto)])
            achadas = [r for r, n in contagem.items() if n]
            self.assertEqual(achadas, [regra], texto)

    def test_frase_certa_nao_acusa(self):
        self.assertEqual(sum(gramatica.contar([grupo("the agent reads the file")]).values()), 0)

    def test_pontuacao_e_caixa_nao_atrapalham(self):
        self.assertEqual(gramatica.contar([grupo("The Agent, read it.")])["3a pessoa sem s"], 1)

    def test_a_frase_nao_atravessa_o_limite_de_uma_gravacao(self):
        grupos = [grupo("the agent"), grupo("read it")]
        self.assertEqual(sum(gramatica.contar(grupos).values()), 0)

    def test_por_mil_palavras(self):
        texto = "the agent read it " + "word " * 46
        self.assertEqual(gramatica.por_mil_palavras([grupo(texto)]), 20.0)

    def test_sem_palavras_nao_divide_por_zero(self):
        self.assertIsNone(gramatica.por_mil_palavras([[]]))


if __name__ == "__main__":
    unittest.main()
