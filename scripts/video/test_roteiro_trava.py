import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from scripts.video import roteiro_trava

DEF = "The bakers are the people who knead it."


def roteiro(*textos):
    return {"cenas": {str(n): {"nome": "Cena", "falas": [{"titulo": "t", "texto": t}]} for n, t in enumerate(textos, 1)}}


def rodar(pasta, dados, termos, extra=()):
    caminho = os.path.join(pasta, "parte.json")
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo)
    if termos is not None:
        with open(os.path.join(pasta, "termos.json"), "w", encoding="utf-8") as arquivo:
            json.dump(termos, arquivo)
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        codigo = roteiro_trava.main([caminho, *extra])
    return codigo, saida.getvalue()


class TesteDoComando(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.mapas = os.path.join(self.pasta.name, "videos", "serie", "mapas")
        os.makedirs(self.mapas)
        shutil.copy(os.path.join("scripts", "video", "dados_de_teste", "roteiro", "codigo-mapa.json"), os.path.join(self.mapas, "parte-1-cena-9.json"))
        ambiente = mock.patch.dict(os.environ, {"HOME_PESSOAL": self.pasta.name})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def test_roteiro_limpo_sai_com_zero(self):
        termos = {"termos": [{"termo": "bakers", "definicao": DEF}]}
        codigo, texto = rodar(self.pasta.name, roteiro(DEF, "Each baker waits."), termos)
        self.assertEqual(codigo, 0)
        self.assertIn("2 frases; 1 termos no glossário; ACUSAÇÕES: 0", texto)

    def test_cada_acusacao_sai_com_um_e_aparece_na_saida(self):
        termos = {"termos": [{"termo": "bakers", "definicao": DEF}]}
        dados = roteiro("The bakers wait.", DEF, "See part two.")
        codigo, texto = rodar(self.pasta.name, dados, termos)
        self.assertEqual(codigo, 1)
        self.assertIn("[termo-antes-da-definicao]", texto)
        self.assertIn("[um-video-so]", texto)

    def test_o_glossario_vem_de_termos_json_ao_lado_ou_do_argumento(self):
        outro = os.path.join(self.pasta.name, "outro.json")
        with open(outro, "w", encoding="utf-8") as arquivo:
            json.dump({"termos": [{"termo": "bakers", "definicao": DEF}]}, arquivo)
        self.assertEqual(rodar(self.pasta.name, roteiro(DEF), {"termos": []}, ["--termos", outro])[0], 0)
        self.assertIn("0 termos", rodar(self.pasta.name, roteiro(DEF), {"termos": []})[1])

    def test_o_glossario_da_propria_parte_vale_mais_que_o_termos_json_da_pasta(self):
        propria = os.path.join(self.pasta.name, "parte-termos.json")
        with open(propria, "w", encoding="utf-8") as arquivo:
            json.dump({"termos": [{"termo": "bakers", "definicao": DEF}]}, arquivo)
        self.assertIn("1 termos", rodar(self.pasta.name, roteiro(DEF), {"termos": []})[1])
        os.remove(propria)
        self.assertIn("0 termos", rodar(self.pasta.name, roteiro(DEF), {"termos": []})[1])

    def test_sem_mapa_a_saida_diz_qual_mapa_vale_e_com_mapa_nao_diz(self):
        saida = rodar(self.pasta.name, roteiro("Hello."), {"termos": []})[1]
        self.assertIn("sem --mapa: usando o mapa da série de código, ", saida)
        self.assertIn("parte-1-cena-9.json", saida)
        padaria = os.path.join("scripts", "video", "dados_de_teste", "roteiro", "padaria-mapa.json")
        self.assertNotIn("sem --mapa", rodar(self.pasta.name, roteiro("Hello."), {"termos": []}, ("--mapa", padaria))[1])

    def test_sem_a_pasta_pessoal_pede_o_mapa_e_com_mapa_roda(self):
        os.remove(os.path.join(self.mapas, "parte-1-cena-9.json"))
        erros = io.StringIO()
        with contextlib.redirect_stderr(erros):
            codigo = rodar(self.pasta.name, roteiro("Hello."), {"termos": []})[0]
        self.assertEqual(codigo, 2)
        self.assertIn("parte-1-cena-9.json", erros.getvalue())
        self.assertIn("passe --mapa", erros.getvalue())
        padaria = os.path.join("scripts", "video", "dados_de_teste", "roteiro", "padaria-mapa.json")
        self.assertEqual(rodar(self.pasta.name, roteiro("Hello."), {"termos": []}, ("--mapa", padaria))[0], 0)

    def test_pelo_comando_do_pacote(self):
        from scripts.video import cli
        caminho = os.path.join(self.pasta.name, "parte.json")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump(roteiro("See part two."), arquivo)
        with open(os.path.join(self.pasta.name, "termos.json"), "w", encoding="utf-8") as arquivo:
            json.dump({"termos": []}, arquivo)
        saida = io.StringIO()
        with mock.patch("os.nice"), contextlib.redirect_stdout(saida):
            codigo = cli.main(["roteiro", caminho])
        self.assertEqual(codigo, 1)
        self.assertIn("[um-video-so]", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
