import json
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from scripts import agy_isolada

PYTHON = str(Path(sys.executable).resolve())
TENTA = """
import json, socket, subprocess, sys

def tentar(o_que):
    try:
        return "consegui " + str(o_que())
    except OSError as erro:
        return type(erro).__name__

segredo, livre, outra = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
print(json.dumps({
    "ler_segredo": tentar(lambda: open(segredo).read()),
    "cat_segredo": subprocess.run(["/bin/cat", segredo], capture_output=True, text=True).stdout,
    "porta_permitida": tentar(lambda: socket.create_connection(("127.0.0.1", livre), 2).close()),
    "outra_porta_local": tentar(lambda: socket.create_connection(("127.0.0.1", outra), 2).close()),
    "soquete_local": tentar(lambda: socket.socket(socket.AF_UNIX).close()),
    "udp": tentar(lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).close()),
    "escrever_na_casa": tentar(lambda: open("ok", "w").write("x")),
}))
"""


class Isolamento(unittest.TestCase):
    def setUp(self):
        fora, casa = tempfile.TemporaryDirectory(dir=Path.home()), tempfile.TemporaryDirectory()
        self.addCleanup(fora.cleanup)
        self.addCleanup(casa.cleanup)
        self.casa, self.segredo = Path(casa.name), Path(fora.name, "segredo.txt")
        self.segredo.write_text("CANARIO-INVENTADO", encoding="utf-8")

    def escutar(self):
        escuta = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(escuta.close)
        return escuta.getsockname()[1]

    def test_processo_preso_nao_le_o_que_e_de_fora_nem_alcanca_a_rede_local(self):
        livre, outra = self.escutar(), self.escutar()
        feito = agy_isolada.preso([PYTHON, "-I", "-c", TENTA, str(self.segredo), str(livre), str(outra)], self.casa, livre, timeout=60)
        self.assertEqual(feito.returncode, 0, feito.stderr)
        visto = json.loads(feito.stdout)
        self.assertEqual(visto["ler_segredo"], "PermissionError")
        self.assertEqual(visto["cat_segredo"], "")
        self.assertTrue(visto["porta_permitida"].startswith("consegui"), visto)
        self.assertEqual((visto["outra_porta_local"], visto["soquete_local"], visto["udp"]), ("PermissionError",) * 3)
        self.assertTrue(visto["escrever_na_casa"].startswith("consegui"), visto)

    def test_ambiente_de_quem_chamou_nao_passa(self):
        feito = agy_isolada.preso([PYTHON, "-I", "-c", "import json, os; print(json.dumps(sorted(os.environ)))"], self.casa, self.escutar(), timeout=60)
        self.assertLessEqual(set(json.loads(feito.stdout)), {"HOME", "TMPDIR", "PATH", "LANG", "LC_CTYPE", "SSH_CONNECTION", "HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"})

    def test_intermediario_recusa_o_que_nao_e_google(self):
        with agy_isolada.saida_so_para_o_google() as (porta, recusados):
            for alvo in ("127.0.0.1:443", "example.com:443", "oauth2.googleapis.com:80", "oauth2.googleapis.com.evil.net:443", "storage.googleapis.com:443"):
                with socket.create_connection(("127.0.0.1", porta), 5) as cliente:
                    cliente.sendall(f"CONNECT {alvo} HTTP/1.1\r\n\r\n".encode())
                    self.assertIn(b"403", cliente.recv(200))
        self.assertEqual(len(recusados), 5)

    def test_endereco_da_abertura_vale_uma_vez(self):
        abertura = threading.Lock()
        self.assertEqual([agy_isolada._pode("www.googleapis.com", "443", abertura) for _ in range(3)], [True, False, False])

    def test_casa_nova_leva_so_a_chave(self):
        conta = self.segredo.parent
        for relativo in (*agy_isolada.CHAVES, ".gemini/antigravity-cli/conversations/velha.db", ".npm/token"):
            arquivo = conta / relativo
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            arquivo.write_text("x", encoding="utf-8")
        agy_isolada.casa_nova(self.casa, conta)
        copiados = {str(p.relative_to(self.casa)) for p in self.casa.rglob("*") if p.is_file()}
        self.assertEqual(copiados, {*agy_isolada.CHAVES, *agy_isolada.MARCAS_DE_SESSAO})


if __name__ == "__main__":
    unittest.main()
