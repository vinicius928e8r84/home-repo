import json, os, pty, stat, subprocess, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCRIPT = Path(__file__).with_name("hostinger_token.py")
BOM = "tok-bom-123"


class Falso(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer " + BOM:
            self.send_response(401)
            self.end_headers()
            return
        corpo = {"/api/billing/v1/payment-methods": [{"id": 1}], "/api/domains/v1/whois": [{"id": 7}, {"id": 8}]}.get(self.path, [])
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(corpo).encode())

    def log_message(self, *args):
        pass


class Token(unittest.TestCase):
    def setUp(self):
        self.servidor = HTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.pasta = tempfile.TemporaryDirectory()
        self.env = Path(self.pasta.name) / "segredos" / "hostinger.env"

    def tearDown(self):
        self.servidor.shutdown()
        self.pasta.cleanup()

    def colar(self, token):
        ambiente = dict(os.environ, HOSTINGER_ENV=str(self.env), HOSTINGER_API_BASE="http://127.0.0.1:%d" % self.servidor.server_port)
        mestre, escravo = pty.openpty()
        processo = subprocess.Popen([sys.executable, "-I", str(SCRIPT)], stdin=escravo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ambiente)
        os.close(escravo)
        aviso = processo.stdout.read(len("Hostinger API token (hidden): "))
        time.sleep(0.5)
        os.write(mestre, (token + "\n").encode())
        saida = aviso.decode() + processo.communicate(timeout=30)[0].decode()
        os.close(mestre)
        return processo.returncode, saida

    def test_token_bom_grava_600_conta_e_nao_imprime(self):
        codigo, saida = self.colar(BOM)
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(self.env.read_text(), "HOSTINGER_API_TOKEN=%s\n" % BOM)
        self.assertEqual(stat.S_IMODE(self.env.stat().st_mode), 0o600)
        self.assertNotIn(BOM, saida)
        self.assertIn("Payment methods on the account: 1", saida)
        self.assertIn("WHOIS profiles on the account: 2", saida)

    def test_token_recusado_nao_grava(self):
        codigo, saida = self.colar("tok-ruim")
        self.assertEqual(codigo, 1, saida)
        self.assertFalse(self.env.exists())
        self.assertNotIn("tok-ruim", saida)

    def test_sem_terminal_recusa(self):
        feito = subprocess.run([sys.executable, "-I", str(SCRIPT)], input=BOM, capture_output=True, text=True, env=dict(os.environ, HOSTINGER_ENV=str(self.env)))
        self.assertEqual(feito.returncode, 2)
        self.assertFalse(self.env.exists())


if __name__ == "__main__":
    unittest.main()
