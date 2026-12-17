import json
import os
import tempfile
import unittest

from scripts.video import roteiro_cenas

ROTEIRO = {"cenas": {
    "2": {"nome": "Recap", "falas": [{"titulo": "t", "texto": "So that was it."}]},
    "1": {"nome": "Hook", "falas": [{"titulo": "a", "texto": "Look here. Do you see it? Yes!"}, {"titulo": "b", "texto": "Next one."}], "ponte": "And now, the map."},
}}
MAPA = [{"cena": 1, "titulo": "Hook", "pontos": [{"modelo": ["One.", "Two."], "ponte": "Bridge."}, {"modelo": ["Three."]}]}]


class TesteDasCenas(unittest.TestCase):
    def test_o_roteiro_vira_cenas_em_ordem_com_ponto_e_ponte(self):
        cenas = roteiro_cenas.do_roteiro(ROTEIRO)
        self.assertEqual([c.numero for c in cenas], [1, 2])
        self.assertEqual([p.onde for p in cenas[0].pontos], ["c1-p1", "c1-p2", "c1-ponte"])
        self.assertEqual(cenas[0].pontos[0].frases, ("Look here.", "Do you see it?", "Yes!"))
        self.assertEqual([c.fecho for c in cenas], [False, True])

    def test_o_mapa_de_fala_vira_as_mesmas_cenas(self):
        cenas = roteiro_cenas.do_mapa(MAPA)
        self.assertEqual(cenas[0].pontos[0].frases, ("One.", "Two.", "Bridge."))
        self.assertEqual([p.onde for p in cenas[0].pontos], ["c1-p1", "c1-p2"])

    def test_o_arquivo_diz_se_e_roteiro_ou_mapa(self):
        self.assertTrue(roteiro_cenas.e_roteiro(ROTEIRO))
        self.assertFalse(roteiro_cenas.e_roteiro(MAPA))
        for dados in (ROTEIRO, MAPA):
            with tempfile.TemporaryDirectory() as pasta:
                caminho = os.path.join(pasta, "x.json")
                with open(caminho, "w", encoding="utf-8") as arquivo:
                    json.dump(dados, arquivo)
                self.assertTrue(roteiro_cenas.frases_de(roteiro_cenas.ler(caminho)))

    def test_o_fecho_vem_da_marca_ou_do_nome(self):
        self.assertTrue(roteiro_cenas.e_fecho("Whatever", True))
        self.assertTrue(roteiro_cenas.e_fecho("recap of it", None))
        self.assertFalse(roteiro_cenas.e_fecho("Hook", None))

    def test_a_frase_nao_corta_em_abreviacao_minuscula(self):
        self.assertEqual(roteiro_cenas.frases_do_texto("See e.g. this. Okay?"), ("See e.g. this.", "Okay?"))


if __name__ == "__main__":
    unittest.main()
