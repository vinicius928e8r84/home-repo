import json
import os
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

GH_FALSO = """#!/bin/sh
case "$*" in
  *environments/publicacao/secrets*) echo ANKIWEB_USUARIO; echo CLOUDFLARE_ACCOUNT_ID ;;
  *environments/release/secrets*) echo CHAVE_PRIVADA_DE_ATUALIZACAO ;;
esac
exit 0
"""
SSH_FALSO = """#!/bin/sh
cat > /dev/null
echo '{"arquivo": true, "dominios": {"github.com": {"n": 2, "vivos": 2, "criado": "2026-12-10", "expira": "2027-12-13"}}}'
"""


@unittest.skipIf(os.name == "nt", "os falsos são scripts de shell")
class AtualizarDeVerdade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.estado = os.path.join(self.tmp.name, "estado")
        os.makedirs(self.estado)
        bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(bin)
        for nome, texto in (("gh", GH_FALSO), ("ssh-falso", SSH_FALSO)):
            with open(os.path.join(bin, nome), "w", encoding="utf-8") as f:
                f.write(texto)
            os.chmod(os.path.join(bin, nome), 0o755)
        self.ambiente = dict(os.environ, CREW_STATE_DIR=self.estado, PATH=bin + os.pathsep + os.environ["PATH"], CREW_SSH=os.path.join(bin, "ssh-falso"))
        self.trava = os.path.join(self.estado, "_logins.lock")

    def atualizar(self):
        with open(self.trava, "w"):
            pass
        return subprocess.run([sys.executable, os.path.join(RAIZ, "scripts", "logins.py"), "atualizar"], cwd=RAIZ, env=self.ambiente,
                              capture_output=True, text=True, encoding="utf-8", timeout=120)

    def test_logins_py_atualizar_confere_grava_o_cache_e_solta_a_trava(self):
        feito = self.atualizar()
        self.assertEqual((feito.returncode, feito.stdout, feito.stderr), (0, "", ""))
        with open(os.path.join(self.estado, "_logins.json"), encoding="utf-8") as f:
            itens = {chave: r["estado"] for chave, r in json.load(f)["itens"].items()}
        self.assertEqual(itens["segredo:PerpetualMiner/publicacao/ANKIWEB_USUARIO"], "ok")
        self.assertEqual(itens["segredo:PerpetualMiner/publicacao/ANKIWEB_SENHA"], "falta")
        self.assertEqual(itens["segredo:Nova-AI/release/CHAVE_PRIVADA_DE_ATUALIZACAO"], "ok")
        self.assertEqual(itens["sessao:github.com"], "ok")
        self.assertEqual(itens["sessao:ankiweb.net"], "falta")
        self.assertTrue(os.path.exists(os.path.join(self.estado, "_atraso.json")))
        self.assertFalse(os.path.exists(self.trava))


if __name__ == "__main__":
    unittest.main()
