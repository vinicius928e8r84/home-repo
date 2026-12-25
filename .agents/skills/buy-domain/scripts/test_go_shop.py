import os, subprocess, sys, tempfile, unittest
from pathlib import Path

GO = Path(__file__).with_name("go.py")
STUB = """import os, sys
n = os.path.basename(__file__)
open(os.environ["LOG"], "a").write(n + " " + " ".join(sys.argv[1:]) + "\\n")
cod = os.environ.get("COD_" + n.split(".")[0], "0").split(",")
print(os.environ.get("DIZ_" + n.split(".")[0], ""))
print(os.environ.get("ERRO_" + n.split(".")[0], ""), file=sys.stderr)
cont = os.environ["LOG"] + "." + n
v = int(open(cont).read()) if os.path.exists(cont) else 0
open(cont, "w").write(str(v + 1))
sys.exit(int(cod[min(v, len(cod) - 1)]))
"""


class GoShop(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        r = Path(self.pasta.name)
        for n in ("hostinger.py", "vps_site.py"):
            (r / n).write_text(STUB)
        self.log = r / "log"
        self.env = dict(os.environ, LOG=str(self.log), GO_HOSTINGER=str(r / "hostinger.py"), GO_VPS_SITE=str(r / "vps_site.py"), GO_IP="203.0.113.7", GO_WAIT="0")

    def tearDown(self):
        self.pasta.cleanup()

    def rodar(self, *args, **env):
        f = subprocess.run([sys.executable, "-I", str(GO), *args], capture_output=True, text=True, env=dict(self.env, **env), timeout=60)
        linhas = self.log.read_text().splitlines() if self.log.exists() else []
        return f.returncode, [l for l in linhas], f.stdout

    def test_caminho_completo_na_ordem_com_o_ip(self):
        codigo, log, _ = self.rodar("ex.shop", "--confirm-price", "1.99", "--site-dir", self.pasta.name)
        self.assertEqual(codigo, 0)
        self.assertEqual(log, ["hostinger.py buy ex.shop --confirm-price 1.99", "hostinger.py dns ex.shop 203.0.113.7", "vps_site.py ex.shop --site-dir " + self.pasta.name])

    def test_preco_pendente_para_antes_do_dns_e_do_nginx(self):
        codigo, log, _ = self.rodar("ex.shop", COD_hostinger="4")
        self.assertEqual((codigo, len(log)), (4, 1))

    def test_dns_ainda_espalhando_repete_o_site_ate_subir(self):
        codigo, log, _ = self.rodar("ex.shop", COD_vps_site="3,3,0")
        self.assertEqual(codigo, 0)
        self.assertEqual(sum(l.startswith("vps_site") for l in log), 3)

    def test_dns_que_nunca_chega_sai_com_7(self):
        codigo, log, _ = self.rodar("ex.shop", COD_vps_site="3", GO_TRIES="2")
        self.assertEqual((codigo, sum(l.startswith("vps_site") for l in log)), (7, 2))

    def test_falha_do_dns_na_hostinger_nao_mexe_no_nginx(self):
        codigo, log, _ = self.rodar("ex.shop", COD_hostinger="0,5")
        self.assertEqual(codigo, 7)
        self.assertFalse(any(l.startswith("vps_site") for l in log))

    def test_compra_com_qualquer_codigo_para_tudo_numa_tentativa_e_mostra_a_mensagem_inteira(self):
        for cod in ("1", "2", "3", "4", "7", "8", "9"):
            with self.subTest(cod=cod):
                self.log.unlink(missing_ok=True)
                codigo, log, saida = self.rodar("ex.shop", "--confirm-price", "1.99", COD_hostinger=cod, DIZ_hostinger="linha um\nlinha dois", ERRO_hostinger="Traceback\nmotivo " + "x" * 400 + " fim")
                self.assertEqual((codigo, log), (int(cod), ["hostinger.py buy ex.shop --confirm-price 1.99"]))
                for trecho in ("linha um", "linha dois", "Traceback", "x" * 400 + " fim", "STOP %s" % cod):
                    self.assertIn(trecho, saida)

    def test_erro_do_dns_e_do_site_tambem_aparece(self):
        _, _, saida = self.rodar("ex.shop", COD_hostinger="0,5", ERRO_hostinger="o DNS quebrou assim")
        self.assertIn("o DNS quebrou assim", saida)
        _, _, saida = self.rodar("ex.shop", COD_hostinger="0", COD_vps_site="7", ERRO_vps_site="o site quebrou assim")
        self.assertIn("o site quebrou assim", saida)

    def test_site_only_nao_compra_nem_mexe_no_dns(self):
        codigo, log, saida = self.rodar("ex.shop", "--site-only")
        self.assertEqual((codigo, log), (0, ["vps_site.py ex.shop"]))
        self.assertIn("must point to 203.0.113.7", saida)


if __name__ == "__main__":
    unittest.main()
