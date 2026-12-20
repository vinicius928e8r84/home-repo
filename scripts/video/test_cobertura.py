import json
import os
import tempfile
import unittest

from scripts.video import cobertura

KIT = {
    "cena": 1, "cobrir": [{"id": "c1-k1"}, {"id": "c1-k2"}],
    "pontos": [{"frases": [{"id": "c1-p1-f1", "linhas": ["Look at this."]}, {"id": "c1-p1-f10", "linhas": ["Then this."]}, {"id": "c1-p1-f2", "linhas": ["And this."]}]}],
}


def garimpo(escolhidas=(), regravar=(), cobrir=None):
    frases = [{"id": i, "melhor": {"sessao": "s"}, "regravar": None} for i in escolhidas]
    frases += [{"id": i, "melhor": None, "regravar": "motivo"} for i in regravar]
    return {"frases": frases, "cobrir": cobrir if cobrir is not None else [{"id": "c1-k1", "frases": ["c1-p1-f1"]}, {"id": "c1-k2", "frases": [], "regravar": "x"}]}


class Cobertura(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        with open(os.path.join(self.pasta.name, "cena_1.json"), "w", encoding="utf-8") as arquivo:
            json.dump(KIT, arquivo)

    def tearDown(self):
        self.pasta.cleanup()

    def verificar(self, g, texto=""):
        return cobertura.verificar(1, g, texto, self.pasta.name)

    def test_tudo_escolhido_passa(self):
        self.assertEqual(self.verificar(garimpo(["c1-p1-f1", "c1-p1-f10", "c1-p1-f2"])), [])

    def test_frase_sem_tomada_reprova_com_o_nome_dela(self):
        faltas = self.verificar(garimpo(["c1-p1-f1", "c1-p1-f2"]))
        self.assertEqual(len(faltas), 1)
        self.assertIn("c1-p1-f10", faltas[0])
        self.assertIn("Then this.", faltas[0])

    def test_regravar_no_garimpo_cobre_a_frase(self):
        self.assertEqual(self.verificar(garimpo(["c1-p1-f1", "c1-p1-f2"], ["c1-p1-f10"])), [])

    def test_linha_do_regravar_md_cobre_so_o_id_inteiro(self):
        faltas = self.verificar(garimpo(["c1-p1-f1"]), "- c1-p1-f10: o clique não saiu\n")
        self.assertEqual(len(faltas), 1)
        self.assertIn("c1-p1-f2", faltas[0])

    def test_linha_do_regravar_md_de_f10_nao_cobre_f1(self):
        faltas = self.verificar(garimpo(["c1-p1-f2"]), "- c1-p1-f10: motivo\n")
        self.assertEqual(len(faltas), 1)
        self.assertIn("“Look at this.”", faltas[0])

    def test_item_cobrir_com_linha_no_regravar_md_passa(self):
        g = garimpo(["c1-p1-f1", "c1-p1-f10", "c1-p1-f2"], cobrir=[{"id": "c1-k1", "frases": ["c1-p1-f1"]}])
        self.assertEqual(self.verificar(g, "- c1-k2: não foi dito\n"), [])

    def test_item_cobrir_sem_pedaco_nem_regravar_reprova(self):
        faltas = self.verificar(garimpo(["c1-p1-f1", "c1-p1-f10", "c1-p1-f2"], cobrir=[{"id": "c1-k1", "frases": ["c1-p1-f1"]}]))
        self.assertEqual(faltas, ["item cobrir sem pedaço escolhido nem linha em regravar.md: c1-k2"])

    def test_tabela_de_pecas_sem_peca_numa_frase_reprova(self):
        caminho = os.path.join(self.pasta.name, "pecas.json")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump({"frases": [{"id": "c1-p1-f1", "pecas": [{}]}, {"id": "c1-p1-f10", "pecas": []}, {"id": "c1-p1-f2", "pecas": [{}]}]}, arquivo)
        faltas = cobertura.sem_peca_na_tabela(1, caminho, self.pasta.name)
        self.assertEqual(len(faltas), 1)
        self.assertIn("c1-p1-f10", faltas[0])


if __name__ == "__main__":
    unittest.main()
