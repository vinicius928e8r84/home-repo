import unittest
from urllib.parse import unquote

from scripts.posts_x import mao, saiu, test_mao
from scripts.video import votar_navegador

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

FURO = '<img src=x onerror="window.furo = 1"><b>oi</b> & "aspas"'
TROCADO = "o post foi trocado. Recarregue a página"
CELULAR = """
window.enviados = []
navigator.canShare = () => true
navigator.share = async dados => { window.enviados.push([dados.text, await dados.files[0].text()]) }
"""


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
        self.contexto.add_init_script(CELULAR)
        self.pagina = self.contexto.new_page()
        self.pagina.set_default_timeout(5000)

    def abrir(self):
        self.pagina.goto(f"http://127.0.0.1:{self.servidor.server_port}/")
        self.pagina.wait_for_function("!document.getElementById('abrir').disabled || document.getElementById('estado').textContent")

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

    def sem_furo(self, onde):
        self.pagina.wait_for_timeout(100)
        self.assertEqual(self.pagina.locator(f"{onde} img, {onde} b").count(), 0)
        self.assertIsNone(self.pagina.evaluate("window.furo ?? null"))

    def test_texto_e_aviso_com_html_aparecem_como_texto(self):
        self.mudar(FURO + "\n\nfim", aviso=FURO)
        self.abrir()
        self.assertEqual(self.pagina.locator("#texto p").all_text_contents(), [FURO, "fim"])
        self.assertEqual(self.pagina.text_content("#aviso"), FURO)
        self.sem_furo("#texto")
        self.sem_furo("#aviso")
        self.assertEqual(unquote(self.pagina.get_attribute("#so_texto", "href").partition("text=")[2]), FURO + "\n\nfim")

    def test_erro_com_html_aparece_como_texto(self):
        self.pagina.route("**/ja-postei", lambda rota: rota.fulfill(status=409, json={"erro": FURO}))
        self.abrir()
        self.tocar_ja_postei()
        self.assertEqual(self.estado(), FURO)
        self.sem_furo("#estado")

    def test_abrir_no_x_leva_o_texto_e_a_imagem(self):
        self.abrir()
        self.pagina.click("#abrir")
        self.pagina.wait_for_function("window.enviados.length")
        imagem = (self.pasta / "i.png").read_bytes().decode(errors="replace")
        self.assertEqual(self.pagina.evaluate("window.enviados"), [[test_mao.TEXTO, imagem]])

    def trocar_post(self):
        (self.pasta / "i.png").write_bytes(b"\x89PNG do post novo")
        self.mudar("Texto B")

    def test_post_trocado_enquanto_a_pagina_carrega_manda_recarregar(self):
        self.pagina.route("**/imagem.png*", lambda rota: (self.trocar_post(), rota.continue_()))
        self.abrir()
        self.pagina.evaluate("document.getElementById('abrir').click()")
        self.pagina.wait_for_timeout(200)
        self.assertEqual(self.pagina.evaluate("window.enviados"), [])
        self.assertEqual((self.estado(), self.pagina.is_enabled("#abrir")), (TROCADO, False))

    def test_tocar_na_imagem_depois_da_troca_nao_abre_a_do_post_novo(self):
        self.abrir()
        for trocar, esperado in ((lambda: None, 200), (self.trocar_post, 409)):
            trocar()
            with self.contexto.expect_page() as nova:
                self.pagina.click("#imagem")
            nova.value.wait_for_load_state()
            _, _, caminho = nova.value.url.partition(str(self.servidor.server_port))
            self.assertEqual(self.pedir(caminho)[0], esperado)

    def test_cancelar_a_pergunta_nao_anota(self):
        self.abrir()
        [pergunta] = self.tocar_ja_postei(aceitar=False)
        self.pagina.wait_for_timeout(200)
        self.assertIn("I thought this was fake", pergunta)
        self.assertEqual((saiu.ler(self.pasta), self.estado(), self.pagina.is_enabled("#postei")), ([], "", True))

    def test_confirmar_anota_e_o_botao_fica_desligado_ao_reabrir(self):
        self.abrir()
        self.assertEqual(len(self.tocar_ja_postei()), 1)
        self.assertEqual((self.estado(), len(saiu.ler(self.pasta))), ("Anotado e avisado", 1))
        self.abrir()
        self.assertEqual(self.estado(), "Este post já está anotado como publicado")
        self.assertFalse(self.pagina.is_enabled("#postei"))

    def test_parecido_avisa_na_tela_e_o_botao_anota(self):
        self.mudar("I tested claude.ai")
        self.postei(self.post()["versao"])
        self.mudar("I tested cursor.com")
        self.abrir()
        self.assertEqual(self.estado(), "Parecido com um post que saiu há menos de 28 dias. Confira antes de postar")
        self.tocar_ja_postei()
        self.assertEqual((self.estado(), len(saiu.ler(self.pasta))), ("Anotado e avisado", 2))

    def test_aviso_que_falhou_e_dito(self):
        self.servidor.avisar = lambda _: False
        self.abrir()
        self.tocar_ja_postei()
        self.assertEqual((self.estado(), len(saiu.ler(self.pasta))), ("Anotado, mas o aviso ao chief falhou", 1))

    def test_recusa_do_servidor_mostra_o_motivo_e_deixa_tentar_de_novo(self):
        self.abrir()
        (self.pasta / mao.VERSOES).unlink()
        self.tocar_ja_postei()
        self.assertEqual(self.estado(), "não conheço esta versão. Recarregue a página")
        self.assertEqual((saiu.ler(self.pasta), self.pagina.is_enabled("#postei")), ([], True))


if __name__ == "__main__":
    unittest.main()
