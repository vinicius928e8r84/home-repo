import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

CREW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "crew.py")


class SpawnComRequestFileIlegivel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.state = os.path.join(self.tmp, "state")
        repos = os.path.join(self.tmp, "repos.json")
        with open(repos, "w", encoding="utf-8") as f:
            json.dump({"home-repo": {"path": os.path.join(self.tmp, "repo"), "remote": "x", "short": "home"}}, f)
        self.env = dict(os.environ, CREW_STATE_DIR=self.state, CREW_REPOS=repos, CREW_CHIEF_AQUI="", CREW_CHIEF_EM="")

    def spawn(self, caminho):
        feito = subprocess.run([sys.executable, "-I", CREW, "spawn", "home-repo", "teste", "--request-file", caminho, "--done", "x",
                                "--dry-run", "--host", "local"], env=self.env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(feito.returncode, 1, feito.stderr)
        self.assertNotIn("Traceback", feito.stderr)
        saida = json.loads(feito.stdout)
        self.assertFalse(saida["ok"])
        self.assertEqual(saida["step"], "request")
        self.assertIn(caminho, saida["error"])
        self.assertFalse(os.path.exists(os.path.join(self.state, "home-teste")))
        return saida["error"]

    def test_arquivo_que_nao_existe(self):
        self.spawn(os.path.join(self.tmp, "nao-existe.md"))

    def test_arquivo_que_nao_e_utf8(self):
        caminho = os.path.join(self.tmp, "latin1.md")
        with open(caminho, "wb") as f:
            f.write(b"pedido com acento: \xe9\xff")
        self.assertIn("UTF-8", self.spawn(caminho))

    def test_pasta_no_lugar_do_arquivo(self):
        self.spawn(self.tmp)


if __name__ == "__main__":
    unittest.main()
