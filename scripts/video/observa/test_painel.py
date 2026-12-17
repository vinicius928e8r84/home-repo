import os
import re
import tempfile
import unittest

from scripts.video.observa import exemplo, painel, painel_svg


def gerar(raiz, estado=None):
    return painel.gerar(raiz, estado, exemplo.CONFIG, "2026-12-17T10:00+00:00")


class Pagina(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = exemplo.raiz_de_exemplo(pasta.name)
        self.html = gerar(self.raiz)

    def test_e_uma_pagina_estatica_com_o_visual_do_lavish(self):
        self.assertTrue(self.html.startswith("<!doctype html>"))
        for trecho in ("daisyui", "tailwindcss/browser", "<svg", "<title>", 'id="parte-1"', 'id="parte-2"', 'id="metas"'):
            self.assertIn(trecho, self.html)
        self.assertNotIn("<script src=\"http://", self.html)

    def test_traz_custo_tokens_horas_do_dono_comentarios_e_travas_de_cada_parte(self):
        for texto in ("Custo estimado (US$)", "Tokens", "Horas de IA", "Horas do dono", "Comentários do dono", "Travas novas", "Cota de 7 dias"):
            self.assertIn(texto, self.html)
        self.assertIn("≈ R$ 50,00", self.html)
        self.assertIn("≈ R$ 25,00", self.html)

    def test_a_coluna_da_cota_diz_que_e_estimativa(self):
        self.assertIn("Cota de 7 dias (%, est.)", self.html)
        self.assertIn("Cota 7 dias (est.)", self.html)

    def test_compara_a_parte_dois_com_a_um(self):
        self.assertIn("caiu 50,0%", self.html)
        self.assertIn("caindo", self.html)

    def test_avisa_que_o_custo_e_estimativa_e_mostra_o_astra_sem_numero(self):
        self.assertIn("estimativa de teste", self.html)
        self.assertIn("desconhecido: sem número", self.html)
        self.assertIn("igual a claude-opus-5-5", self.html)

    def test_texto_do_registro_nao_injeta_html(self):
        pasta = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(pasta))
        raiz = exemplo.gravar_parte(pasta, 1, [exemplo.sessao(1, "roteiro")])
        atribuicoes = {**exemplo.ATRIBUICOES, "workers": {}}
        estado = exemplo.estado(os.path.join(pasta, "est"), [exemplo.metrica("home-<b>x</b>", "t")], {"home-<b>x</b>": "video"})
        html = painel.gerar(raiz, estado, (exemplo.TABELA, atribuicoes), "g")
        self.assertNotIn("<b>x</b>", html)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)

    def test_fora_das_partes_conta_a_ferramenta_e_lista_quem_nao_tem_atribuicao(self):
        with tempfile.TemporaryDirectory() as pasta:
            estado = exemplo.estado(pasta, [exemplo.metrica("home-trava1", "a"), exemplo.metrica("home-novo", "b")], {"home-novo": "video"})
            fora = painel.fora_das_partes(estado, exemplo.ATRIBUICOES, exemplo.TABELA)
        self.assertEqual((fora["ferramenta"]["sessoes"], fora["ferramenta"]["tokens"], fora["sem_atribuicao"]), (1, 1000, ["home-novo"]))
        self.assertEqual(fora["sem_medida"], ["home-edicao-a", "home-edicao-b", "home-roteiro-a"])

    def test_gravar_cria_a_pasta(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "a", "b", "painel.html")
            painel.gravar("x", caminho)
            with open(caminho, encoding="utf-8") as arquivo:
                self.assertEqual(arquivo.read(), "x")


class Numeros(unittest.TestCase):
    def test_formato_brasileiro(self):
        self.assertEqual(painel_svg.numero_br(1234567.891, 2), "1.234.567,89")
        self.assertEqual(painel_svg.numero_br(5, 0), "5")

    def test_barras_tem_titulo_e_uma_barra_por_item(self):
        svg = painel_svg.barras("g", "Custo", [("a", 1.0), ("b", 3.0)], lambda v: f"US$ {v}")
        self.assertEqual(len(re.findall("<rect", svg)), 2)
        self.assertIn("<title>a: US$ 1.0</title>", svg)
        self.assertIn("Sem dados", painel_svg.barras("g", "Custo", [], str))


if __name__ == "__main__":
    unittest.main()
