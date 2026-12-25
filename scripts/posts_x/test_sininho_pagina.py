import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from scripts.coletor import guarda
from scripts.posts_x import sininho, sininho_pagina, site
from scripts.posts_x.test_sininho import AGORA, HORA, Base
from scripts.posts_x.test_site import navegador_existe
from scripts.posts_x.x_falso_sininho import SininhoFalso, aviso

SO_A_PAGINA = [("GET", "/i/api/avisos?robo=true"), ("GET", "/notifications")]
QUANDO = AGORA - timedelta(minutes=10)


class Interpretar(unittest.TestCase):
    def linha(self, **mais):
        padrao = {"tipo": "notification", "titulo": "New post notifications for Amiga", "links": ["/amiga/status/1"]}
        return padrao | {"quando": "2026-01-11T11:55:00.000Z", "texto": "um agente", "respostas": ""} | mais

    def posts(self, **mais):
        return sininho_pagina.interpretar([self.linha(**mais)])["posts"]

    def test_so_o_endereco_de_um_post_do_x_vira_link(self):
        self.assertEqual(self.posts()[0]["numero"], "1")
        self.assertEqual(self.posts(links=["https://x.com/amiga/status/22", "/amiga"])[0]["numero"], "22")
        ruins = ["https://mau.com/amiga/status/1", "//mau.com/amiga/status/1", "https://x.com@example.com/amiga/status/1", "javascript:alert(1)"]
        ruins += ["/amiga/status/1/photo/1", "/amiga/status/1?x=/../..", "/amiga/status/1\n<b>", "/ami ga/status/1", "/i/status/1"]
        ruins += ["/amiga/status/١", "http://x.com/amiga/status/1", "https://x.com.mau.com/amiga/status/1", f"/{'a' * 16}/status/1", "http://[x"]
        for ruim in ruins:
            leitura = sininho_pagina.interpretar([self.linha(links=[ruim])])
            self.assertEqual(leitura, {"posts": [], "sem_link": 1}, ruim)

    def test_so_aviso_de_conta_com_sino(self):
        for titulo in ("New post notifications for A and 2 others", "New Tweet notification for A", "Novas notificações de posts de A"):
            self.assertEqual(len(self.posts(titulo=titulo)), 1, titulo)
        self.assertEqual(self.posts(titulo="Amiga liked your post"), [])
        self.assertEqual(self.posts(tipo="tweet"), [])

    def test_aviso_que_junta_posts_ou_sem_hora_nao_vira_link(self):
        for mais in ({"links": ["/a/status/1", "/b/status/2"]}, {"links": []}, {"quando": None}, {"quando": "ontem"}):
            self.assertEqual(sininho_pagina.interpretar([self.linha(**mais)]), {"posts": [], "sem_link": 1})

    def test_numero_de_respostas(self):
        casos = {"": None, "Reply": None, "0": 0, " 30 ": 30, "1,234": 1234, "1.234": 1234}
        self.assertEqual({texto: self.posts(respostas=texto)[0]["respostas"] for texto in casos}, casos)
        for texto in ("1.2K", "3 mil", "31+", "٣"):
            self.assertGreater(self.posts(respostas=texto)[0]["respostas"], sininho.RESPOSTAS, texto)

    def test_artigo_de_tipo_desconhecido_e_tela_diferente(self):
        self.assertRaises(site.TelaDiferente, sininho_pagina.interpretar, [self.linha(tipo="cartaoNovo")])
        self.assertEqual(sininho_pagina.interpretar([]), {"posts": [], "sem_link": 0})


@unittest.skipUnless(navegador_existe(), "sem Chromium nem Playwright neste ambiente")
class NaPagina(Base):
    def setUp(self):
        super().setUp()
        self.falso = SininhoFalso()
        self.addCleanup(self.falso.fechar)
        self.falso.avisos = [aviso(1, QUANDO)]
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.perfil, self.espera = Path(temporaria.name) / "navegador", 60_000

    def ler(self):
        self.leituras += 1
        return sininho_pagina.ler(self.falso.base, self.perfil, self.espera)

    def test_avisa_o_post_da_conta_com_sino(self):
        self.falso.avisos = [
            aviso(3, QUANDO, tipo="tweet", titulo="mencionou você", conta="chata", links=["/chata/status/3"]),
            aviso(2, QUANDO, texto="outro assunto"),
            aviso(1, QUANDO, texto="um <img src=/furo> agente", respostas="12"),
        ]
        self.assertEqual(
            self.rodar(),
            ["vale responder: @amiga postou há 10 min sobre agente. https://x.com/amiga/status/1 (quem responde é você)"],
        )
        self.assertTrue(self.ligado())

    def test_so_leitura_sai_e_nenhuma_outra_pagina_abre(self):
        self.falso.falhas = ["", "janela"]
        self.rodar()
        self.rodar(AGORA + 3 * HORA)
        self.assertEqual(self.leituras, 2)
        self.assertEqual(sorted(self.falso.pedidos), sorted(SO_A_PAGINA * 2))

    def test_ajudante_deixado_no_perfil_pelo_envio_nao_fura_o_bloqueio(self):
        with site.janela(self.perfil) as pagina:
            pagina.goto(f"{self.falso.base}/notifications")
            pagina.evaluate("navigator.serviceWorker.ready.then(() => 1)")
        self.assertIn("/sw.js", self.falso.caminhos())
        self.assertIn(("POST", "/telemetria"), self.falso.pedidos)
        self.falso.pedidos.clear()
        self.assertEqual(len(self.rodar()), 1)
        self.assertEqual(sorted(self.falso.pedidos), SO_A_PAGINA)

    def test_a_automacao_fica_a_vista(self):
        self.rodar()
        self.assertIn("HeadlessChrome", self.falso.navegador)
        self.assertIn("/i/api/avisos?robo=true", self.falso.caminhos())

    def test_login_captcha_aviso_conta_errada_ou_tela_diferente_param_e_avisam_uma_vez(self):
        motivos = {"login": "outra página", "captcha": "captcha ou aviso", "aviso": "captcha ou aviso", "outra_conta": "a conta aberta"}
        motivos |= {"nome_parecido": "a conta aberta", "sumiu": "não apareceu", "desvio": "outra página", "recarrega": "outra página"}
        motivos |= {"troca": "outra página", "recusa": "recusou a página (429)"}
        for falha, motivo in motivos.items():
            with self.subTest(falha):
                self.setUp()
                self.falso.falhas = [falha]
                self.espera = {"sumiu": 4000, "desvio": 20_000, "recarrega": 20_000}.get(falha, 60_000)
                self.assertEqual((self.rodar(), self.ligado()), ([], False))
                self.assertIn(motivo, "|".join(self.paradas()))
                pedidos = list(self.falso.pedidos)
                self.assertLessEqual(set(pedidos), {*SO_A_PAGINA, ("GET", "/i/flow/login")})
                self.rodar(AGORA + 3 * HORA)
                self.assertEqual((self.paradas(), self.falso.pedidos), ([], pedidos))

    def test_verificacao_so_em_texto_para(self):
        self.falso.falhas = ["faixa"]
        self.assertEqual((self.rodar(), self.ligado()), ([], False))
        self.assertIn("pediu verificação", self.paradas()[0])

    def test_frase_de_verificacao_dentro_de_um_post_nao_para(self):
        self.falso.avisos = [aviso(1, QUANDO, texto="o agente pede: verify your identity")]
        self.assertEqual((len(self.rodar()), self.ligado()), (1, True))

    def test_tela_vazia_nao_e_tela_diferente(self):
        self.falso.avisos = []
        self.assertEqual((self.rodar(), self.ligado()), ([], True))

    def test_usa_a_trava_do_envio_com_o_navegador_aberto(self):
        ocupada, conferir = [], sininho_pagina._conferir

        def espiar(*resto):
            with self.assertRaises(BlockingIOError), guarda.tranca(self.pasta, esperar=False):
                pass
            ocupada.append(True)
            return conferir(*resto)

        with mock.patch.object(sininho_pagina, "_conferir", espiar):
            self.rodar()
        self.assertEqual((len(ocupada), self.ligado()), (2, True))

    def test_o_perfil_e_o_mesmo_do_envio(self):
        self.assertEqual(sininho_pagina.ler.__defaults__[:2], (site.BASE, site.PERFIL))


del Base

if __name__ == "__main__":
    unittest.main()
