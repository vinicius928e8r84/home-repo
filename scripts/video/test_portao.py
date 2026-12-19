import contextlib
import hashlib
import io
import os
import tempfile
import unittest
from html.parser import HTMLParser

from scripts.video import portao, votar_roteiro
from scripts.video.laco_dados import gravar_json, mapa_com_prosodia, mapa_limpo, prosodia_limpa


def rodar(argv):
    saida, erro = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
        codigo = portao.main(argv)
    return codigo, saida.getvalue(), erro.getvalue()


class Atributos(HTMLParser):
    def __init__(self):
        super().__init__()
        self.achados = {}

    def handle_starttag(self, tag, atributos):
        if any(nome == portao.SELO for nome, _ in atributos):
            self.achados = dict(atributos)


def atributos_do(trecho):
    leitor = Atributos()
    leitor.feed(trecho)
    return leitor.achados


class Selo(unittest.TestCase):
    def test_mapa_limpo_tem_zero_acusacoes_e_o_sha256_do_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = mapa_com_prosodia(pasta)
            selo = portao.selo_do_mapa(caminho)
            with open(caminho, "rb") as arquivo:
                esperado = hashlib.sha256(arquivo.read()).hexdigest()
        self.assertEqual((selo["acusacoes"], selo["sha256"], selo["frases"]), (0, esperado, 2))

    def test_o_trecho_da_pagina_passa_no_votar(self):
        with tempfile.TemporaryDirectory() as pasta:
            selo = portao.selo_do_mapa(mapa_com_prosodia(pasta))
        atributos = atributos_do(portao.trecho_da_pagina(selo))
        self.assertEqual(votar_roteiro.faltas_do_selo(atributos, selo["sha256"]), [])

    def test_mutante_mapa_com_acusacao_reprova_no_portao_e_o_selo_reprova_no_votar(self):
        mapa = mapa_limpo()
        mapa[0]["pontos"][1]["modelo"] = ["So you do not need to open every file in the repo."]
        with tempfile.TemporaryDirectory() as pasta:
            caminho = mapa_com_prosodia(pasta, mapa, prosodia_limpa())
            codigo, saida, _ = rodar([caminho])
            selo = portao.selo_do_mapa(caminho)
        self.assertEqual(codigo, 1)
        self.assertGreaterEqual(selo["acusacoes"], 1)
        self.assertIn("reprovado: o roteiro não vai ao dono", saida)
        self.assertNotIn(portao.SELO, saida)
        faltas = votar_roteiro.faltas_do_selo(atributos_do(portao.trecho_da_pagina(selo)), selo["sha256"])
        self.assertEqual(len(faltas), 1)
        self.assertIn("declara", faltas[0])

    def test_mapa_sem_prosodia_acusa_cada_frase(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = gravar_json(pasta, "mapa_fala.json", mapa_limpo())
            selo = portao.selo_do_mapa(caminho, completa=True)
            padrao = portao.selo_do_mapa(caminho)
        self.assertEqual(selo["por_regra"], {"ligacao": 1, "prosodia": 2})
        self.assertEqual(padrao["por_regra"], {"ligacao": 1})

    def test_comando_limpo_sai_com_zero_e_grava_o_selo(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = mapa_com_prosodia(pasta)
            saida_json = os.path.join(pasta, "selo.json")
            codigo, saida, _ = rodar([caminho, "--saida", saida_json])
            self.assertTrue(os.path.getsize(saida_json) > 0)
        self.assertEqual(codigo, 0)
        self.assertIn("aprovado: o roteiro pode ir ao dono", saida)
        self.assertIn(f'{portao.SELO} data-acusacoes="0"', saida)

    def test_mapa_que_nao_existe_e_erro_de_uso(self):
        codigo, _, erro = rodar(["/tmp/nada-238.json"])
        self.assertEqual(codigo, 2)
        self.assertIn("não existe", erro)


if __name__ == "__main__":
    unittest.main()
