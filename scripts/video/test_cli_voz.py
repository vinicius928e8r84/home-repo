import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video import cli

FRASE = "So look at this, do you see it?"
PROSODIA = {
    "frase": FRASE,
    "forte": ["see"],
    "blocos": ["So look at this,", "do you see it?"],
    "entonacao": "pergunta",
    "intencao": "segura",
}
MAPA = [{"cena": 1, "titulo": "Hook", "tela": "Map", "pontos": [{"modelo": [FRASE], "ponte": None, "en": {"say": []}}]}]


def rodar(argv):
    saida = io.StringIO()
    with mock.patch("os.nice"), contextlib.redirect_stdout(saida):
        return cli.main(argv), saida.getvalue()


class TesteDoComandoVoz(unittest.TestCase):
    def mapa(self, pasta, com_prosodia):
        roteiro = Path(pasta, "roteiro")
        roteiro.mkdir()
        (roteiro / "mapa_fala.json").write_text(json.dumps(MAPA), encoding="utf-8")
        if com_prosodia:
            (roteiro / "prosodia.json").write_text(json.dumps([PROSODIA]), encoding="utf-8")
        return str(roteiro / "mapa_fala.json")

    def test_mutante_o_mapa_mostra_a_escrita_com_as_regras_de_roteiro_nos_dois_caminhos(self):
        longa = " ".join(["go"] * 40) + "."
        for extra in ([], ["--aprovar"]):
            with self.subTest(extra), tempfile.TemporaryDirectory() as pasta:
                mapa = Path(self.mapa(pasta, True))
                dados = json.loads(mapa.read_text(encoding="utf-8"))
                dados[0]["pontos"][0]["modelo"] += ["The test was written by the agent.", longa]
                mapa.write_text(json.dumps(dados), encoding="utf-8")
                texto = rodar(["voz", str(mapa), *extra])[1]
                self.assertIn("[ativa]", texto)
                self.assertNotIn("[curta]", texto)

    def test_cena_sem_titulo_nao_derruba_e_avisa(self):
        with tempfile.TemporaryDirectory() as pasta:
            mapa = Path(self.mapa(pasta, True))
            self.assertNotIn("sem título", rodar(["voz", str(mapa)])[1])
            mapa.write_text(json.dumps([{**MAPA[0], "titulo": None}]), encoding="utf-8")
            codigo, texto = rodar(["voz", str(mapa)])
        self.assertEqual(codigo, 0)
        self.assertIn("cena 1: sem título", texto)

    def test_voz_pendurado_no_esqueleto_sai_com_zero_num_mapa_completo(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, texto = rodar(["voz", self.mapa(pasta, True)])
        self.assertEqual(codigo, 0)
        self.assertIn("PROBLEMAS: 0 (regras antigas)", texto)

    def test_voz_sai_com_um_quando_falta_a_prosodia(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, texto = rodar(["voz", self.mapa(pasta, False), "--prosodia-completa"])
        self.assertEqual(codigo, 1)
        self.assertIn("sem mapa de prosódia", texto)

    def test_voz_sem_a_chave_so_pede_a_fala_corrida_e_a_falta_dela_e_so_experimental(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, texto = rodar(["voz", self.mapa(pasta, False)])
        self.assertEqual(codigo, 0)
        self.assertIn("experimental: reprovaria: 2 acusações", texto)
        self.assertIn("[ligacao]", texto)

    def test_as_opcoes_do_voz_passam_inteiras(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, texto = rodar(["voz", self.mapa(pasta, True), "--meta", "6", "7"])
        self.assertEqual(codigo, 1)
        self.assertIn("fora da meta de 6 a 7 min", texto)

    def test_voz_help_mostra_a_ajuda_do_voz(self):
        texto = io.StringIO()
        with self.assertRaises(SystemExit) as saida, mock.patch("os.nice"), contextlib.redirect_stdout(texto):
            cli.main(["voz", "--help"])
        self.assertEqual(saida.exception.code, 0)
        self.assertIn("--aprovar", texto.getvalue())


if __name__ == "__main__":
    unittest.main()
