import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import regras, roteiro_cenas, roteiro_passos, roteiro_trava

DEF_A = "The bakers are the people who knead it."
DEF_B = "The deletion test removes one piece to see what breaks."
MAPA = ("--mapa", "scripts/video/dados_de_teste/roteiro/padaria-mapa.json")
TERMOS = [{"termo": "bakers", "definicao": DEF_A}, {"termo": "deletion test", "definicao": DEF_B}]


def roteiro(*cenas):
    return {"cenas": {str(n): {"nome": "Cena", "falas": [{"titulo": "t", "texto": texto} for texto in falas]} for n, falas in enumerate(cenas, 1)}}


def gravar(pasta, dados, termos):
    caminho = os.path.join(pasta, "parte.json")
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo)
    with open(os.path.join(pasta, "termos.json"), "w", encoding="utf-8") as arquivo:
        json.dump({"termos": termos}, arquivo)
    return caminho


def achados_de(dados, termos=TERMOS):
    with tempfile.TemporaryDirectory() as pasta:
        return roteiro_passos.novos_por_ponto(roteiro_cenas.ler(gravar(pasta, dados, termos)), termos)


class Mutantes(unittest.TestCase):
    def test_mutante_dois_termos_novos_no_mesmo_ponto_reprova(self):
        junto = achados_de(roteiro([f"{DEF_A} {DEF_B}"]))
        self.assertEqual([(a.regra, a.onde) for a in junto], [("passo-novo", "c1-p1")])
        self.assertIn("bakers", junto[0].detalhe)
        self.assertIn("deletion test", junto[0].detalhe)
        self.assertEqual(achados_de(roteiro([DEF_A, DEF_B])), [])
        self.assertEqual(achados_de(roteiro([DEF_A], [DEF_B])), [])
        self.assertEqual(achados_de(roteiro([f"{DEF_A} {DEF_A}"]), TERMOS[:1]), [])
        self.assertEqual(achados_de(roteiro([DEF_A, f"{DEF_B} The bakers wait."])), [])
        ja = [{**TERMOS[0], "ja_explicado": True}, TERMOS[1]]
        self.assertEqual(achados_de(roteiro([f"{DEF_A} {DEF_B}"]), ja), [])
        def_b_cita_a = "The deletion test shows what the bakers lose."
        self.assertEqual(achados_de(roteiro([def_b_cita_a, DEF_A]), [TERMOS[0], {"termo": "deletion test", "definicao": def_b_cita_a}]), [])
        self.assertEqual(roteiro_passos.TERMOS_NOVOS_POR_PONTO, 1)

    def test_a_trava_e_experimental_e_a_promocao_muda_o_codigo_de_saida(self):
        self.assertTrue(regras.experimental("passo-novo-por-ponto"))
        with tempfile.TemporaryDirectory() as pasta:
            caminho = gravar(pasta, roteiro([f"{DEF_A} {DEF_B}"]), TERMOS)
            saida = io.StringIO()
            with contextlib.redirect_stdout(saida):
                codigo = roteiro_trava.main([caminho, *MAPA])
            self.assertEqual(codigo, 0)
            self.assertIn("experimental: reprovaria: 1 acusações", saida.getvalue())
            self.assertIn("[passo-novo]", saida.getvalue())
            saida = io.StringIO()
            with mock.patch.object(roteiro_trava.regras, "experimental", return_value=False), contextlib.redirect_stdout(saida):
                codigo = roteiro_trava.main([caminho, *MAPA])
            self.assertEqual(codigo, 1)
            self.assertNotIn("experimental", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
