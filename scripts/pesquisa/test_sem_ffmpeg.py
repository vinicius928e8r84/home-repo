import os
import subprocess
import sys
import tempfile
import unittest


class TestSemFfmpeg(unittest.TestCase):
    def test_test_quadros_pula_quando_nao_ha_ffmpeg(self):
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with tempfile.TemporaryDirectory() as vazia:
            resposta = subprocess.run([sys.executable, "-m", "unittest", "scripts.pesquisa.test_quadros"], cwd=raiz, env=dict(os.environ, PATH=vazia),
                                      capture_output=True, text=True, check=False)
        self.assertEqual(resposta.returncode, 0, resposta.stderr)


if __name__ == "__main__":
    unittest.main()
