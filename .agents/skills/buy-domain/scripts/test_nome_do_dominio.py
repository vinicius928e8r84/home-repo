import unittest

from falso_vps import ComFalsos

INJETA = "x.invalid; return 200 injetado; index y"
FORA = "../conf.d/fora.conf"
MAUS = (INJETA, FORA, "ex.localhost\nreturn", "ex.localhost\n", "ex_1.localhost", "www.-ex.localhost", "ex-.localhost", "ex..localhost", "ex.localhost.", "a" * 64 + ".localhost")
MAUS_SHOP = ("ex; return 200 injetado; x.shop", "../conf.d/fora.shop", "ex\nx.shop", "ex_1.shop", "ex-.shop", "ex..shop", "a" * 64 + ".shop")


class NomeDoDominio(ComFalsos):
    def setUp(self):
        super().setUp()
        (self.raiz / "conf.d").mkdir()
        self.env["GO_HOSTINGER"] = self.env["GO_VPS_SITE"] = str(self.raiz / "sudo")

    def arquivos(self):
        return sorted(str(c.relative_to(self.raiz)) for c in self.raiz.rglob("*"))

    def recusa(self, script, nome):
        (self.raiz / "chamadas.log").unlink(missing_ok=True)
        antes = self.arquivos()
        feito = self.rodar(script, nome)
        self.assertEqual(self.chamadas(), [], "algum comando rodou")
        self.assertEqual(self.arquivos(), antes, "algum arquivo foi gravado")
        self.assertEqual(feito.returncode, 7, feito.stdout + feito.stderr)
        self.assertIn("not a domain name", feito.stdout)

    def test_vps_site_recusa_antes_de_qualquer_arquivo_ou_comando(self):
        for nome in MAUS:
            with self.subTest(nome=nome):
                self.recusa("vps_site.py", nome)

    def test_go_recusa_antes_de_qualquer_arquivo_ou_comando(self):
        for nome in MAUS_SHOP:
            with self.subTest(nome=nome):
                self.recusa("go.py", nome)

    def test_nome_bom_em_maiusculas_sobe_em_minusculas(self):
        feito = self.rodar("vps_site.py", "Ex.LOCALHOST")
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        self.assertTrue(self.site.exists())


if __name__ == "__main__":
    unittest.main()
