import unittest

from scripts.video.escrita import conferencia, leitura

LONGA = "Your agent opens the folder and reads each file from top to bottom, and the owner waits for the list with a cup of coffee in the kitchen"


class ExcecaoNaLinha(unittest.TestCase):
    def conferir(self, marca):
        return conferencia.do_texto(f"Your turn\n\n{LONGA} {marca}\n", "post")

    def test_com_motivo_aceita_e_mostra_o_motivo(self):
        resultado = self.conferir("<!-- escrita-ok curta: é citação -->")
        self.assertEqual(resultado.avisos, [])
        self.assertIn("aceito pela exceção: é citação", "\n".join(conferencia.linhas(resultado)))

    def test_sem_motivo_de_outra_regra_ou_com_nome_errado_nao_vale(self):
        self.assertEqual([a.regra for a in self.conferir("<!-- escrita-ok curta -->").avisos], ["curta", "excecao"])
        self.assertEqual([a.regra for a in self.conferir("<!-- escrita-ok ativa: outra -->").avisos], ["curta"])
        self.assertEqual([a.regra for a in self.conferir("<!-- escrita-ok crta: erro -->").avisos], ["curta", "excecao"])

    def test_mutante_na_linha_vizinha_nao_vale_e_avisa(self):
        for texto in (f"<!-- escrita-ok curta: citação -->\n{LONGA}\n", f"{LONGA}\n<!-- escrita-ok curta: citação -->\n"):
            with self.subTest(texto[:12]):
                avisos = conferencia.do_texto(texto, "post").avisos
                self.assertEqual([a.regra for a in avisos], ["curta", "excecao"])
                self.assertIn("mesma linha da frase", avisos[1].melhor)

    def test_no_roteiro_a_excecao_na_traducao_avisa_e_o_exemplo_em_codigo_nao(self):
        for solta in ("- You wait here.\n  *Você espera aqui.* <!-- escrita-ok ativa: citação -->\n", "- You wait here.\n\n**Tela** <!-- escrita-ok ativa: citação -->\n\nA map.\n"):
            with self.subTest(solta):
                frases = leitura.do_texto(f"**Fala**\n\n{solta}", tipo="roteiro")
                self.assertEqual([f.texto for f in frases], ["You wait here."])
                self.assertEqual([a.regra for a in conferencia.conferir(frases).avisos], ["excecao"])
        self.assertEqual(conferencia.do_texto("You wait.\n\n```\n<!-- escrita-ok ativa: exemplo -->\n```\n", "pagina").avisos, [])

    def test_no_ponto_do_roteiro(self):
        dados = {"cenas": {"1": {"nome": "Hook", "falas": [{"texto": LONGA, "escrita_ok": ["curta: ele fala assim"]}, {"texto": LONGA}]}}}
        resultado = conferencia.conferir(leitura.do_roteiro(dados))
        self.assertEqual([a.onde for a in resultado.avisos], ["c1-p2"])
        self.assertEqual([motivo for _a, motivo in resultado.aceitos], ["ele fala assim"])


if __name__ == "__main__":
    unittest.main()
