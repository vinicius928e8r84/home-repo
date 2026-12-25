import unittest

from falso_vps import MOTIVO_DO_CERTBOT, ComFalsos


class SiteComFalsos(ComFalsos):
    def test_certificado_renovado_recarrega_o_nginx(self):
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        chamada = self.chamadas("certbot")[0]
        self.assertIn("--deploy-hook", chamada)
        self.assertEqual(chamada[chamada.index("--deploy-hook") + 1], "systemctl reload nginx")

    def test_falha_do_certbot_chama_uma_vez_e_diz_o_motivo_com_codigo_proprio(self):
        (self.raiz / "certbot-falha").write_text(MOTIVO_DO_CERTBOT)
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual((feito.returncode, len(self.chamadas("certbot"))), (10, 1), feito.stdout)
        self.assertIn(MOTIVO_DO_CERTBOT, feito.stdout)

    def test_dns_que_nao_chegou_segue_com_codigo_3_e_nao_chama_o_certbot(self):
        self.env["BUY_IP"] = "192.0.2.9"
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual((feito.returncode, self.chamadas("certbot")), (3, []), feito.stdout)

    def test_site_dir_que_nao_existe_e_erro_antes_de_gravar(self):
        feito = self.rodar("vps_site.py", "ex.localhost", "--site-dir", str(self.raiz / "nao-existe"))
        self.assertEqual((feito.returncode, self.chamadas()), (7, []), feito.stdout)
        self.assertIn("nao-existe", feito.stdout)

    def test_rodar_de_novo_no_ar_nunca_passa_pela_versao_so_http(self):
        self.assertEqual(self.rodar("vps_site.py", "ex.localhost").returncode, 0)
        self.assertEqual(self.conferidos(), ["http", "https"])
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        self.assertEqual(self.conferidos(), ["http", "https", "https"])
        self.assertEqual(len(self.chamadas("certbot")), 1)


if __name__ == "__main__":
    unittest.main()
