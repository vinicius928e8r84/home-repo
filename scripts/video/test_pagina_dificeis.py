import json
import os
import re
import tempfile
import unittest
from unittest import mock

from scripts.video import pagina_dificeis

DIFICEIS = {"palavras": [
    {"palavra": "callers", "motivos": ["0% de acerto em 14 vezes na gravação"], "ditos": ["colors"], "treino": 0, "erros_treino": 0, "gravacao": 14, "erros_gravacao": 14},
    {"palavra": "seam", "motivos": ["0% de acerto em 8 vezes na gravação"], "ditos": ["sin, sim and scene"], "treino": 0, "erros_treino": 0, "gravacao": 8, "erros_gravacao": 8},
]}
MAPA = [
    {"cena": 6, "pontos": [{"en": {"say": [{"word": "callers", "respell": "KAW-lerz", "ipa": "ˈkɔːlərz", "tip": "the aw of law"}]}}]},
    {"cena": 12, "pontos": [{"en": {"say": [{"word": "seam", "respell": "SEEM", "ipa": "siːm", "tip": "rhymes with team"}, "texto solto"]}}]},
]


def gravar_json(caminho, conteudo):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(conteudo, arquivo)


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def ler_texto(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return arquivo.read()


def tocar(caminho):
    with open(caminho, "wb"):
        pass


class Pagina(unittest.TestCase):
    def setUp(self):
        self.html = pagina_dificeis.pagina(DIFICEIS, MAPA)

    def test_o_contrato_de_voto_tem_os_itens_as_opcoes_e_o_resumo(self):
        itens = json.loads(re.search(r"data-voto-itens='([^']*)'", self.html).group(1))
        self.assertEqual(itens, ["callers", "seam"])
        self.assertEqual(self.html.count("data-voto-opcao="), 3)
        self.assertEqual(self.html.count("data-voto-resumo"), 2)

    def test_cada_item_tem_o_cartao_com_a_dica_e_a_cena_do_mapa(self):
        self.assertIn('data-palavra="callers"', self.html)
        self.assertIn("KAW-lerz", self.html)
        self.assertIn("cena 12", self.html)

    def test_a_palavra_fora_do_mapa_diz_fora_do_mapa(self):
        self.assertIn("fora do mapa", pagina_dificeis.pagina(DIFICEIS, MAPA[:1]))

    def test_o_resultado_nao_fica_escondido_por_css_e_sim_pelo_atributo_hidden(self):
        self.assertIn('<section id="fim" hidden>', self.html)
        self.assertIn("getElementById('fim').hidden = false", self.html)
        self.assertNotIn("display: none", self.html.replace("[hidden] { display: none !important; }", ""))

    def test_a_pagina_tem_o_diagrama_e_os_descartados_reais(self):
        self.assertIn("<svg", self.html)
        self.assertIn("c9-p2-d3", self.html)
        self.assertIn("weight", self.html)

    def test_main_grava_o_html_e_diz_o_caminho(self):
        pasta = tempfile.mkdtemp()
        dificeis, mapa, saida = (os.path.join(pasta, n) for n in ("d.json", "m.json", "x/i.html"))
        gravar_json(dificeis, DIFICEIS)
        gravar_json(mapa, MAPA)
        with mock.patch("sys.stdout"):
            self.assertEqual(pagina_dificeis.main([dificeis, "--mapa", mapa, "--saida", saida]), 0)
        self.assertIn("data-voto-itens", ler_texto(saida))

    def test_arquivo_que_nao_existe_sai_com_2(self):
        with mock.patch("sys.stderr"):
            self.assertEqual(pagina_dificeis.main(["nao.json", "--mapa", "nao.json"]), 2)


if __name__ == "__main__":
    unittest.main()
