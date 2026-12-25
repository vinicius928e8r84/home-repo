import json
import unittest

from scripts.posts_x import saiu, test_mao
from scripts.video import votar_navegador

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

FURO = '<img src=x onerror="window.furo = 1"><b>oi</b> & "aspas"'
PARECIDO = "Parecido com um post que saiu há menos de 28 dias. Confira antes de postar"


@unittest.skipUnless(sync_playwright, "playwright não instalado: use o venv do vídeo")
class Pagina(test_mao.Base):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.navegador = cls.playwright.chromium.launch(executable_path=votar_navegador.achar_chromium(), args=["--no-sandbox"])
        cls.addClassCleanup(cls.navegador.close)

    def setUp(self):
        super().setUp()
        self.contexto = self.navegador.new_context(has_touch=True, is_mobile=True)
        self.addCleanup(self.contexto.close)
        self.pagina = self.contexto.new_page()
        self.pagina.set_default_timeout(5000)

    def abrir(self):
        self.pagina.goto(f"http://127.0.0.1:{self.servidor.server_port}/")
        self.pagina.wait_for_function("document.getElementById('titulo').textContent !== 'Carregando…'")

    def ate_o_fim(self):
        versao = self.post()["versao"]
        self.abrir()
        self.pagina.evaluate("v => localStorage.setItem('passo2:' + v, JSON.stringify({n: 2}))", versao)
        self.abrir()

    def tocar_ja_postei(self, aceitar=True):
        perguntas = []

        def responder(pergunta):
            perguntas.append(pergunta.message)
            pergunta.accept() if aceitar else pergunta.dismiss()

        self.pagina.once("dialog", responder)
        self.pagina.click("#postei")
        if aceitar:
            self.pagina.wait_for_function("!['', 'Anotando…'].includes(document.getElementById('estado').textContent)")
        return perguntas

    def estado(self):
        return self.pagina.text_content("#estado")

    def test_texto_e_aviso_com_html_aparecem_como_texto(self):
        self.mudar(FURO, aviso=FURO)
        self.abrir()
        self.assertEqual(self.pagina.text_content("#texto"), FURO)
        self.assertEqual(self.pagina.text_content("#aviso"), "texto antigo, ainda sem revisão · " + FURO)
        self.pagina.wait_for_timeout(100)
        self.assertIsNone(self.pagina.evaluate("window.furo ?? null"))

    def test_cancelar_a_pergunta_nao_anota(self):
        self.ate_o_fim()
        [pergunta] = self.tocar_ja_postei(aceitar=False)
        self.pagina.wait_for_timeout(200)
        self.assertIn("I thought this was fake", pergunta)
        self.assertEqual(saiu.ler(self.pasta), [])

    def test_parecido_avisa_na_tela_e_deixa_anotar(self):
        self.mudar("I tested claude.ai")
        self.postei(self.post()["versao"])
        self.mudar("I tested cursor.com")
        self.abrir()
        self.assertEqual(self.estado(), PARECIDO)
        self.ate_o_fim()
        self.tocar_ja_postei()
        self.assertEqual((self.estado(), len(saiu.ler(self.pasta))), ("Anotado e avisado", 2))

    def test_post_trocado_enquanto_a_pagina_carrega_nao_mostra_a_imagem_nova(self):
        def trocar(rota):
            (self.pasta / "i.png").write_bytes(b"\x89PNG do post novo")
            self.mudar("Texto B")
            rota.continue_()

        self.pagina.route("**/imagem.png*", trocar)
        self.pagina.goto(f"http://127.0.0.1:{self.servidor.server_port}/")
        self.pagina.wait_for_function("document.getElementById('estado').textContent")
        self.assertIn("Recarregue", self.estado())
        self.assertIsNone(self.pagina.get_attribute("#imagem", "src"))
        self.assertEqual(json.loads(self.pedir("/post.json")[1])["texto"], "Texto B")


if __name__ == "__main__":
    unittest.main()
