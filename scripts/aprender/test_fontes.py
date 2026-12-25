import unittest

from scripts.aprender import fontes
from scripts.aprender.amostra import AGORA, DIA, Amostra


class Fontes(Amostra):
    def leitura(self, **mais):
        return fontes.Leitura(self.pasta, self.videos, self.barra, AGORA, **mais)

    def gerais(self, **mais):
        return fontes.gerais(self.leitura(**mais))

    def pessoais(self, **mais):
        return fontes.pessoais(self.leitura(**mais))

    def tudo(self):
        return str(self.gerais())

    def test_revisao_de_post_leva_proposto_nota_e_texto_final(self):
        self.post(["Hoje eu revolucionei tudo", "Hoje eu mudei uma coisa"], ["turquesa fosca"])
        nota = self.gerais()[0]
        self.assertEqual(
            (nota["proposto"], nota["dele"], nota["final"], nota["data"]),
            ("Hoje eu revolucionei tudo", ["turquesa fosca"], "Hoje eu mudei uma coisa", DIA),
        )

    def test_na_edicao_so_o_que_ele_digitou_conta_como_fala_dele(self):
        self.post(["o agente escreveu isto aqui", "o agente escreveu turquesa lilás aqui"], mudou="você trocou: texto")
        edicao = self.gerais()[0]
        self.assertEqual(edicao["dele"], ["turquesa lilás"])

    def test_corte_do_roteiro_vale_como_o_que_ele_nao_quer(self):
        notas = {"n1": {"tipo": "cortar", "texto": "", "pedacos": [{"texto": "um tanto bobo isso"}], "em": 1772000000000}}
        self.escrever(self.videos / "revisao-de-roteiro/r.json", {"notas": notas})
        self.assertEqual([(u["origem"], u["dele"]) for u in self.gerais()], [("cortou", ["um tanto bobo isso"])])

    def test_so_a_fala_dele_nunca_as_pastas_proibidas_nem_o_resto_do_filtrado(self):
        self.falas("minha fala sobre testes")
        self.escrever(self.pasta / "bruto/whatsapp.jsonl", [{"tipo": "zap", "texto": "ISCA-bruto"}])
        self.escrever(self.pasta / "entrada/x.jsonl", [{"tipo": "fala", "texto": "ISCA-entrada"}])
        self.escrever(self.pasta / f"autoconhecimento/{DIA}.md", "> ISCA-intimo\n")
        self.escrever(self.pasta / "filtrado/2026-03-08.jsonl", [{"tipo": "citacao", "texto": "ISCA-citacao"}])
        self.assertIn("minha fala sobre testes", self.tudo())
        self.assertNotIn("ISCA", self.tudo())

    def test_assunto_intimo_marcado_ou_reconhecido_fica_fora(self):
        self.falas("fui ao psiquiatra e tomei o remedio da depressao", "o teste falha primeiro")
        self.assertEqual([u["dele"] for u in self.gerais()], [["o teste falha primeiro"]])

    def test_nome_de_terceiro_e_segredo_saem_antes_de_chegar_ao_modelo(self):
        self.escrever(self.pasta / "terceiros.txt", "Fulano Beltrano\n")
        self.falas("o Fulano Beltrano mandou a chave " + "ghp_" + "abcd" * 9 + "")
        self.assertNotIn("Beltrano", self.tudo())
        self.assertNotIn("ghp_abc", self.tudo())

    def test_o_pessoal_e_o_que_ele_disse_e_o_coletor_marcou_como_intimo(self):
        self.bruto("ia", {"texto": "dormi mal de novo"}, {"texto": "o teste passou"})
        self.marcados("dormi mal de novo", "resumo que ninguem disse")
        self.assertEqual([u["dele"] for u in self.pessoais(intimo=True)], [["dormi mal de novo"]])

    def test_mensagem_de_outra_pessoa_marcada_como_intima_nunca_sai(self):
        self.bruto("whatsapp", {"autor": "eu", "texto": "conversa minha"}, {"autor": "a1b2", "texto": "segredo da outra pessoa"})
        self.marcados("conversa minha", "segredo da outra pessoa")
        self.assertEqual([u["dele"] for u in self.pessoais(zap=True, intimo=True)], [["conversa minha"]])

    def test_whatsapp_so_entra_quando_pedido(self):
        self.bruto("whatsapp", {"autor": "eu", "texto": "conversa minha"})
        self.marcados("conversa minha")
        self.falas("conversa aberta no zap", tipo="zap")
        self.assertEqual((self.gerais(), self.pessoais(intimo=True)), ([], []))
        self.assertEqual([u["dele"] for u in self.gerais(zap=True)], [["conversa aberta no zap"]])
        self.assertEqual(len(self.pessoais(zap=True, intimo=True)), 1)

    def test_o_intimo_so_sai_quando_pedido_mesmo_com_o_whatsapp_ligado(self):
        self.bruto("ia", {"texto": "dormi mal de novo"})
        self.bruto("whatsapp", {"autor": "eu", "texto": "conversa minha"})
        self.marcados("dormi mal de novo", "conversa minha")
        self.assertEqual((self.gerais(zap=True), self.pessoais(), self.pessoais(zap=True)), ([], [], []))

    def test_texto_repassado_ou_colado_nao_conta_como_fala_dele(self):
        alheios = ["**Trecho** colado de outro lugar", "Nota do Dono: texto repassado por um programa"]
        self.bruto("ia", *({"texto": texto} for texto in alheios))
        self.marcados(*alheios)
        self.assertEqual(self.pessoais(intimo=True), [])


if __name__ == "__main__":
    unittest.main()
