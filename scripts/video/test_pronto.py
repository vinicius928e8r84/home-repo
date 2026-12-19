import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import cli, pronto
from scripts.video.test_pronto_mutantes import JANELAS, MAPA, pasta_com_imagens

TREINO = {"cenas": [{"cena": 1}, {"cena": 2}]}


def escrever(pasta, nome, dados):
    caminho = os.path.join(pasta, nome)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo)
    return caminho


def rodar(argv):
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        return pronto.main(argv), saida.getvalue()


class TesteDoComando(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        pasta_com_imagens(self.pasta.name)
        self.mapa = escrever(self.pasta.name, "mapa_fala.json", MAPA)
        self.treino = escrever(self.pasta.name, "dados.json", TREINO)
        self.abrir = escrever(self.pasta.name, "abrir-no-pc.json", JANELAS)

    def test_tudo_certo_sai_com_zero_e_mostra_as_cenas_de_cada_fonte(self):
        codigo, texto = rodar([self.mapa, "--treino", self.treino, "--abrir-no-pc", self.abrir, "--cenas", "1-2"])
        self.assertEqual(codigo, 0)
        self.assertIn("treino: [1, 2]", texto)
        self.assertIn("ACUSAÇÕES: 0", texto)

    def test_cena_que_falta_no_treino_sai_com_um_e_diz_treino(self):
        treino = escrever(self.pasta.name, "dados.json", {"cenas": [{"cena": 1}]})
        codigo, texto = rodar([self.mapa, "--treino", treino, "--cenas", "1-2"])
        self.assertEqual(codigo, 1)
        self.assertIn("falta a cena 2 em: treino", texto)

    def test_o_bloco_pega_as_cenas_dele_no_mapa(self):
        treino = escrever(self.pasta.name, "dados.json", {"cenas": [{"cena": 1}]})
        _codigo, texto = rodar([self.mapa, "--treino", treino, "--bloco", "A"])
        self.assertIn("ACUSAÇÕES: 0", texto)

    def test_ponto_sem_aponte_e_janela_faltando_saem_juntos(self):
        mapa = copy.deepcopy(MAPA)
        mapa[1]["pontos"][0]["en"].pop("point")
        caminho = escrever(self.pasta.name, "mapa_fala.json", mapa)
        abrir = copy.deepcopy(JANELAS)
        abrir["blocos"]["B"]["janelas"].clear()
        codigo, texto = rodar([caminho, "--abrir-no-pc", escrever(self.pasta.name, "abrir-no-pc.json", abrir)])
        self.assertEqual(codigo, 1)
        self.assertIn("ponto-com-tela-aponte-marque: 1", texto)
        self.assertIn("abrir-no-pc-completo: 1", texto)

    def test_arquivo_que_nao_existe_sai_com_dois(self):
        with contextlib.redirect_stderr(io.StringIO()) as erro:
            codigo, _texto = rodar([self.mapa, "--treino", os.path.join(self.pasta.name, "nao.json")])
        self.assertEqual(codigo, 2)
        self.assertIn("não existe", erro.getvalue())

    def test_o_esqueleto_encaminha_o_pronto(self):
        with mock.patch("os.nice"), contextlib.redirect_stdout(io.StringIO()) as saida:
            codigo = cli.main(["pronto", self.mapa, "--cenas", "1-2"])
        self.assertEqual(codigo, 0)
        self.assertIn("ACUSAÇÕES: 0", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
