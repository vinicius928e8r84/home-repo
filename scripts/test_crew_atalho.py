import json
import os
import subprocess
import sys
import unittest

from scripts.time_pasta import pasta_temporaria

SCRIPTS = os.path.dirname(os.path.abspath(__file__))


class OAtalhoDoNomeAntigo(unittest.TestCase):
    def setUp(self):
        self.estado = pasta_temporaria(self, "crew-atalho-")
        limpo = {nome: valor for nome, valor in os.environ.items() if not nome.startswith(("CREW_", "TIME_", "HERDR_"))}
        self.ambiente = dict(limpo, TIME_STATE_DIR=self.estado)

    def rodar(self, arquivo, *argv):
        return subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, arquivo), *argv], env=self.ambiente,
                              capture_output=True, text=True, encoding="utf-8")

    def test_a_ajuda_e_a_do_time_cli(self):
        velho, novo = self.rodar("crew.py", "--help"), self.rodar("time_cli.py", "--help")
        self.assertEqual(velho.returncode, 0, velho.stderr)
        self.assertIn("the whole Time:", velho.stdout)
        self.assertEqual(velho.stdout.replace("crew.py", "time_cli.py"), novo.stdout)

    def test_o_comando_roda_no_estado_do_time(self):
        feito = self.rodar("crew.py", "fila")
        self.assertEqual(feito.returncode, 0, feito.stderr)
        self.assertEqual(json.loads(feito.stdout), dict(ok=True, fila=[]))
        self.assertIn("_fila.json.lock", os.listdir(self.estado))

    def test_a_falha_sai_com_o_json_e_o_codigo_do_time_cli(self):
        feito = self.rodar("crew.py", "read", "ninguem")
        self.assertEqual(feito.returncode, 1)
        self.assertEqual(json.loads(feito.stdout)["step"], "lookup")

    def test_o_erro_de_argumento_sai_com_o_codigo_do_argparse(self):
        feito = self.rodar("crew.py", "ask", "q", "--recommend", "r", "--para", "ninguem")
        self.assertEqual(feito.returncode, 2)
        self.assertIn("invalid choice", feito.stderr)


if __name__ == "__main__":
    unittest.main()
