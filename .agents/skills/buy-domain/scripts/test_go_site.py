import unittest

from falso_vps import MOTIVO_DO_CERTBOT, ComFalsos


class GoAteOSite(ComFalsos):
    def test_site_only_publica_sem_compra_nem_dns_e_diz_o_ip(self):
        origem = self.raiz / "origem"
        origem.mkdir()
        (origem / "index.html").write_text("<p>pronto</p>")
        feito = self.rodar("go.py", "ex.localhost", "--site-only", "--site-dir", str(origem))
        self.assertEqual(self.chamadas("hostinger"), [])
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        self.assertEqual((self.raiz / "www/ex.localhost/index.html").read_text(), "<p>pronto</p>")
        self.assertIn("A records for ex.localhost and www.ex.localhost must point to 127.0.0.1", feito.stdout)

    def test_site_only_espera_o_dns_pelo_ip_que_anunciou(self):
        self.env["GO_TRIES"] = "2"
        feito = self.rodar("go.py", "ex.localhost", "--ip", "192.0.2.9", "--site-only")
        self.assertEqual((feito.returncode, self.chamadas("certbot"), self.chamadas("hostinger")), (7, [], []), feito.stdout + feito.stderr)
        self.assertIn("must point to 192.0.2.9", feito.stdout)
        self.assertIn("do not resolve to 192.0.2.9 yet", feito.stdout)

    def test_compra_recusada_ensina_o_site_only(self):
        self.env["GO_HOSTINGER"] = str(self.raiz / "nao-existe")
        feito = self.rodar("go.py", "ex.shop")
        self.assertEqual(feito.returncode, 2)
        self.assertIn("--site-only", feito.stdout)

    def test_falha_do_certbot_faz_uma_chamada_e_nao_sessenta(self):
        (self.raiz / "certbot-falha").write_text(MOTIVO_DO_CERTBOT)
        feito = self.rodar("go.py", "ex.localhost", "--site-only")
        self.assertEqual((feito.returncode, len(self.chamadas("certbot"))), (10, 1), feito.stdout[-600:])
        self.assertIn(MOTIVO_DO_CERTBOT, feito.stdout)
        self.assertNotIn("DNS may still be spreading", feito.stdout)

    def test_site_dir_que_nao_existe_para_antes_da_compra(self):
        feito = self.rodar("go.py", "ex.shop", "--confirm-price", "1.99", "--site-dir", str(self.raiz / "nao-existe"))
        self.assertEqual((feito.returncode, self.chamadas()), (7, []), feito.stdout)
        self.assertIn("nao-existe", feito.stdout)


if __name__ == "__main__":
    unittest.main()
