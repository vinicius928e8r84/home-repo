import re
import unittest
from pathlib import Path

FAIXA = Path(__file__).parent / "prototipo_kit" / "web" / "faixa.js"


def teclas(js):
    inicio = js.index("const TECLAS = {")
    return js[inicio : js.index("};", inicio)]


class TestCenaSoPeloBotao(unittest.TestCase):
    def setUp(self):
        self.js = FAIXA.read_text("utf-8")

    def test_nenhuma_tecla_troca_a_cena(self):
        self.assertNotIn("trocarCena", teclas(self.js))

    def test_page_down_e_page_up_andam_o_item(self):
        bloco = teclas(self.js)
        self.assertRegex(bloco, r"PageDown:\s*proximo,")
        self.assertRegex(bloco, r"PageUp:\s*anterior,")

    def test_so_os_dois_botoes_chamam_a_troca_de_cena(self):
        chamadas = re.findall(r"^.*trocarCena\(.*$", self.js, re.MULTILINE)
        fora = [c for c in chamadas if "function trocarCena" not in c]
        self.assertEqual(len(fora), 2)
        self.assertTrue(all('addEventListener("click"' in c for c in fora))
