import unittest
from datetime import datetime, timedelta

from scripts.posts_x import app, escolha, fila, marcar, publicar, site
from scripts.posts_x.test_caminhos_e_checks import DoApp
from scripts.posts_x.test_site import navegador_existe
from scripts.posts_x.x_falso_site import SiteFalso


@unittest.skipUnless(navegador_existe(), "sem Chromium nem Playwright neste ambiente")
class RoboPeloApp(DoApp):
    def setUp(self):
        super().setUp()
        self.falso = SiteFalso(self.x)
        self.addCleanup(self.falso.fechar)

    def caminhos(self, *classe):
        robo = site.Site(self.pasta, self.falso.base, self.pasta.parent / "navegador", 8000)
        return super().caminhos(*classe) | {"site": robo}

    def textos(self):
        return [enviado["texto"] for enviado in self.falso.enviados]

    def aprovados(self):
        return [parte["texto"] for parte in self.dados()["partes"]]

    def test_postar_agora_sai_pelo_robo_e_nada_sai_pela_api(self):
        aprovados = self.aprovados()
        resposta = self.pedir("agora", caminho="site")
        self.assertTrue(resposta["publicado"], resposta)
        self.assertEqual((self.textos(), self.dados()["agenda"]["estado"]), (aprovados, "publicado"))
        self.assertEqual(sum(fila.ler(self.pasta)["gasto"].values()), 0)

    def test_agendado_sai_pelo_robo_na_hora_e_uma_vez_so(self):
        aprovados = self.aprovados()
        quando = marcar.agora_no_fuso(self.pasta) + timedelta(days=1)
        self.pedir("agendar", dia=f"{quando:%Y-%m-%d}", hora="12:00", caminho="site")
        self.assertEqual(self.textos(), [])
        hora = datetime.fromisoformat(fila.ler(self.pasta)["posts"][0]["quando"])
        self.relogio(hora)
        for espera in (0, 5, 40):
            publicar.rodar(self.pasta, hora + timedelta(minutes=espera), self.caminhos())
        self.assertEqual((self.textos(), self.dados()["agenda"]["estado"]), (aprovados, "publicado"))

    def test_robo_que_falha_para_e_a_api_nao_assume(self):
        (self.pasta / site.PARADO).write_text("captcha", encoding="utf-8")
        self.recusa("captcha", "agora", caminho="site")
        self.assertEqual((self.textos(), self.x.no_ar), ([], []))
        self.assertIn("captcha", next(c for c in escolha.lista(self.pasta) if c["id"] == "site")["motivo"])
        self.assertIsNone(app.dados(self.pasta)["posts"][0]["agenda"])
