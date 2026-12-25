import unittest

from scripts.posts_x import api, revisar, site, test_toque
from scripts.posts_x.test_site import navegador_existe
from scripts.posts_x.x_falso_site import SiteFalso


@unittest.skipUnless(navegador_existe(), "sem Chromium nem Playwright neste ambiente")
class BotaoDoRobo(test_toque.ComToque):
    def setUp(self):
        super().setUp()
        self.falso = SiteFalso(self.x)
        self.addCleanup(self.falso.fechar)
        self.site = site.Site(self.pasta, self.falso.base, self.pasta.parent / "navegador", 8000)

    def caminhos(self, classe=api.Api):
        return super().caminhos(classe) | {"site": self.site}

    def test_um_toque_no_robo_manda_as_duas_partes_pelo_navegador(self):
        self.assertEqual(self.tocar(caminho="site"), "Saiu.")
        saiu = [(envio["texto"], len(envio["anexos"]), envio["respostaA"]) for envio in self.falso.enviados]
        self.assertEqual(saiu, [("first part", 1, ""), ("second part", 1, "1")])
        self.assertEqual((self.enviados(), list(self.pasta.glob("LIGADO*"))), ([], []))

    def test_parado_site_recusa_o_toque_sem_abrir_o_navegador(self):
        (self.pasta / site.PARADO).write_text("captcha", encoding="utf-8")
        with self.assertRaises(revisar.Recusa):
            self.tocar(caminho="site")
        self.assertEqual((self.falso.enviados, self.site.perfil.exists()), ([], False))

    def test_verificacao_no_toque_para_o_robo_e_o_proximo_toque_e_recusado(self):
        self.falso.falhas = ["captcha"]
        self.assertIn("0 de 2 no ar", self.tocar(caminho="site"))
        self.assertTrue((self.pasta / site.PARADO).exists())
        with self.assertRaises(revisar.Recusa):
            self.tocar(caminho="site")
        self.assertEqual(self.falso.enviados, [])
