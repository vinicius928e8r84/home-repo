import unittest

from falso_vps import ComFalsos


class SiteComFalsos(ComFalsos):
    def test_certificado_renovado_recarrega_o_nginx(self):
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        chamada = self.chamadas("certbot")[0]
        self.assertIn("--deploy-hook", chamada)
        self.assertEqual(chamada[chamada.index("--deploy-hook") + 1], "systemctl reload nginx")


if __name__ == "__main__":
    unittest.main()
