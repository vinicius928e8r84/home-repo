import os
import shutil
import subprocess
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))


@unittest.skipUnless(shutil.which("node"), "sem node não há como rodar o player")
class TesteDaPagina(unittest.TestCase):
    def test_player_fatias_e_exercicios_no_node(self):
        resultado = subprocess.run(
            ["node", "--test", "--test-timeout=20000", os.path.join(AQUI, "web_testes", "ensaio.teste.mjs")],
            capture_output=True, text=True, timeout=120, check=False,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stdout[-3000:] + resultado.stderr[-1000:])

    def test_pagina_so_carrega_os_modulos_que_existem(self):
        with open(os.path.join(AQUI, "web", "index.html"), encoding="utf-8") as arquivo:
            html = arquivo.read()
        self.assertIn('src="web/principal.mjs"', html)
        for modulo in ("principal", "player", "gravador", "fatias", "exercicios", "painel"):
            self.assertTrue(os.path.exists(os.path.join(AQUI, "web", f"{modulo}.mjs")), modulo)


if __name__ == "__main__":
    unittest.main()
