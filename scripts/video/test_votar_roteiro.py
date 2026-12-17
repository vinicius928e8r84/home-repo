import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import votar, votar_mutantes, votar_roteiro

SHA = "a" * 64
OUTRO = "b" * 64


class Alvo:
    def __init__(self, selo=None, marca=0):
        self.selo, self.marca = selo, marca

    def contar(self, atributo):
        return self.marca if atributo == votar_roteiro.MARCA else 0

    def atributos_de(self, atributo):
        return self.selo


def selo(acusacoes="0", sha=SHA):
    return {votar_roteiro.SELO: "", votar_roteiro.ACUSACOES: acusacoes, votar_roteiro.SHA: sha}


class Mutantes(unittest.TestCase):
    def test_mutante_pagina_de_roteiro_sem_o_resultado_do_voz_reprova(self):
        faltas = votar_roteiro.faltas(Alvo(None, marca=1))
        self.assertEqual(len(faltas), 1)
        self.assertIn("não traz o resultado do voz", faltas[0])
        self.assertEqual(len(votar_roteiro.faltas(Alvo(None), exigir=True)), 1)

    def test_mutante_pagina_com_acusacao_reprova(self):
        for quantas in ("1", "393"):
            faltas = votar_roteiro.faltas(Alvo(selo(quantas), marca=1))
            self.assertEqual(len(faltas), 1, quantas)
            self.assertIn(f"acusou {quantas}", faltas[0])
        self.assertTrue(votar_roteiro.faltas(Alvo(selo("muitas"), marca=1)))
        self.assertTrue(votar_roteiro.faltas(Alvo(selo(""), marca=1)))

    def test_mutante_pagina_sem_sha256_ou_com_o_de_outro_mapa_reprova(self):
        for ruim in ("", "abc", "A" * 64, "g" * 64, SHA + "0"):
            self.assertEqual(len(votar_roteiro.faltas(Alvo(selo(sha=ruim), marca=1))), 1, ruim)
        self.assertEqual(votar_roteiro.faltas(Alvo(selo(), marca=1), mapa_esperado=SHA), [])
        trocado = votar_roteiro.faltas(Alvo(selo(), marca=1), mapa_esperado=OUTRO)
        self.assertEqual(len(trocado), 1)
        self.assertIn("o mapa mudou depois do voz", trocado[0])

    def test_pagina_boa_passa_e_pagina_que_nao_e_de_roteiro_nao_e_cobrada(self):
        self.assertEqual(votar_roteiro.faltas(Alvo(selo(), marca=1)), [])
        self.assertEqual(votar_roteiro.faltas(Alvo(None, marca=0)), [])


class Pagina(unittest.TestCase):
    def test_a_fixture_de_roteiro_traz_o_selo_e_cada_defeito_o_estraga(self):
        boa = votar_mutantes.FIXTURES["roteiro"]
        self.assertIn(votar_roteiro.MARCA, boa)
        for rotulo, trocas in votar_mutantes.DEFEITOS["roteiro"].items():
            with self.subTest(defeito=rotulo):
                self.assertNotEqual(votar_mutantes.mutante(boa, trocas), boa)

    def test_sha256_do_arquivo_e_o_do_conteudo(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "m.json")
            with open(caminho, "wb") as arquivo:
                arquivo.write(b"abc")
            self.assertEqual(votar_roteiro.sha256_do_arquivo(caminho), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")


class Comando(unittest.TestCase):
    def rodar(self, argv, resultado):
        saida, erro = io.StringIO(), io.StringIO()
        chamadas = []

        def falso(origem, **opcoes):
            chamadas.append(opcoes)
            return resultado

        with mock.patch("os.nice"), mock.patch.object(votar, "verificar", falso):
            with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
                codigo = votar.main(argv)
        return codigo, chamadas, erro.getvalue()

    def test_flag_roteiro_e_mapa_chegam_ao_verificador(self):
        ok = {"itens": 1, "votos": 1, "problemas": [], "escritas_barradas": []}
        with tempfile.TemporaryDirectory() as pasta:
            mapa = os.path.join(pasta, "mapa_fala.json")
            with open(mapa, "wb") as arquivo:
                arquivo.write(b"abc")
            self.assertEqual(self.rodar(["p", "--roteiro"], ok)[1], [{"roteiro": True, "mapa": None}])
            self.assertEqual(self.rodar(["p", "--mapa", mapa], ok)[1], [{"roteiro": True, "mapa": votar_roteiro.sha256_do_arquivo(mapa)}])
        self.assertEqual(self.rodar(["p"], ok)[1], [{}])

    def test_mapa_que_nao_existe_e_erro_de_uso(self):
        codigo, _, erro = self.rodar(["p", "--mapa", "/tmp/nada-238.json"], {})
        self.assertEqual(codigo, 2)
        self.assertIn("nada-238", erro)


if __name__ == "__main__":
    unittest.main()
