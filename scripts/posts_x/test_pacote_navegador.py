import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from scripts.posts_x import fila, pacote_exemplo, pacote_tela
from scripts.video.publicar import pacote as pacotes

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

FOTOS = os.environ.get("FOTOS_DA_TELA")
CELULAR, COMPUTADOR = {"width": 390, "height": 844}, {"width": 1440, "height": 900}
FURO = '<img src=x onerror="window.furo = 1"> & "aspas"'


@unittest.skipUnless(sync_playwright, "playwright não instalado: roda no CI")
class Tela(unittest.TestCase):
    APARELHO = CELULAR

    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.navegador = cls.playwright.webkit.launch()
        cls.addClassCleanup(cls.navegador.close)

    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        sem_problema = mock.patch.object(pacotes, "problemas", return_value=[])
        sem_problema.start()
        self.addCleanup(sem_problema.stop)
        self.pasta = pacote_exemplo.montar(Path(temporaria.name))
        self.servidor = pacote_tela.servidor(self.pasta, 0)
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.abrir()

    def abrir(self):
        self.contexto = self.navegador.new_context(viewport=self.APARELHO, has_touch=self.APARELHO is CELULAR, device_scale_factor=2)
        self.addCleanup(self.contexto.close)
        self.erros = []
        self.contexto.on("weberror", lambda erro: self.erros.append(str(erro.error)))
        self.addCleanup(lambda: self.assertEqual(self.erros, []))
        self.pagina = self.contexto.new_page()
        self.pagina.set_default_timeout(5000)
        self.pagina.goto(f"http://127.0.0.1:{self.servidor.server_port}/")
        self.pagina.wait_for_selector(".pes")
        self.pagina.wait_for_timeout(800)

    def foto(self, nome):
        if FOTOS:
            Path(FOTOS).mkdir(parents=True, exist_ok=True)
            self.pagina.wait_for_timeout(300)
            self.pagina.screenshot(path=f"{FOTOS}/pacote-{nome}-{self.APARELHO['width']}.png")

    def estados(self):
        return [p["estado"] for p in fila.ler(self.pasta)["posts"]]

    def ir_para(self, rede):
        self.pagina.click(f".tira button[aria-label^='{rede},']")
        self.pagina.wait_for_timeout(800)

    def test_cada_item_mostra_tudo_e_tem_um_botao_de_aprovar(self):
        for numero, post in enumerate(sorted(fila.ler(self.pasta)["posts"], key=lambda p: p["quando"])):
            self.pagina.click(f".tira button[data-id='{post['id']}']")
            self.assertEqual(self.pagina.locator("[data-a=aprovar]").count(), 1)
            escrito = [e.text_content() for e in self.pagina.query_selector_all("[data-parte]")]
            self.assertEqual(escrito, post["partes"])
            self.assertEqual(self.pagina.text_content("h2"), pacote_tela.pacote.NOMES[fila.rede_de(post)])
            self.assertEqual([e.text_content() for e in self.pagina.query_selector_all("dt")], ["Sai", "Quem vê"])
            self.pagina.wait_for_function("[...document.querySelectorAll('[data-midia]')].every(e => e.videoWidth || e.naturalWidth)")
            largura = self.pagina.evaluate("[document.documentElement.scrollWidth, document.querySelector('.papel').scrollWidth <= document.querySelector('.papel').clientWidth]")
            self.assertEqual(largura, [self.APARELHO["width"], True])
            texto, botao = (self.pagina.locator(alvo).bounding_box() for alvo in ("[data-parte='0']", ".pes"))
            self.assertLess(texto["y"] + 23, botao["y"])
            self.foto(f"{numero}-{fila.rede_de(post)}")

    def test_aprovar_tudo_mostra_antes_o_que_sai_ja(self):
        self.pagina.click("[data-a=tudo]")
        self.foto("aprovar-tudo")
        self.assertEqual(self.pagina.locator(".grupo.ja li").count(), 1)
        self.assertIn("Facebook", self.pagina.text_content(".grupo.ja"))
        self.assertEqual(self.pagina.locator(".grupo li").count(), 7)
        self.assertEqual(set(self.estados()), {"rascunho"})
        self.pagina.wait_for_timeout(800)
        self.pagina.click("[data-a=confirmar]")
        self.pagina.wait_for_selector("[data-a=desfazerUltimos]")
        self.assertEqual(set(self.estados()), {"aprovado"})
        self.assertIn("Se a rede for ligada até", self.pagina.text_content(".sim"))
        self.foto("tudo-aprovado")
        self.pagina.click("[data-a=desfazerUltimos]")
        self.pagina.wait_for_selector("text=Desfeito")
        self.assertEqual(set(self.estados()), {"rascunho"})

    def test_desfazer_tudo_diz_qual_ja_saiu(self):
        self.pagina.click("[data-a=tudo]")
        self.pagina.wait_for_timeout(800)
        self.pagina.click("[data-a=confirmar]")
        self.pagina.wait_for_selector("[data-a=desfazerUltimos]")
        estado = fila.ler(self.pasta)
        next(p for p in estado["posts"] if fila.rede_de(p) == "tiktok")["estado"] = "publicado"
        fila.gravar(estado, self.pasta)
        self.pagina.click("[data-a=desfazerUltimos]")
        self.pagina.wait_for_selector("text=Desfeito, menos: TikTok já saiu")
        self.foto("desfeito-menos-um")
        self.assertEqual((self.estados().count("publicado"), self.estados().count("aprovado")), (1, 0))

    def test_toque_dobrado_nao_aprova_o_item_seguinte(self):
        self.pagina.evaluate("""() => new Promise(fim => {
          const relogio = setInterval(() => document.querySelector('[data-a=aprovar]')?.click(), 20);
          setTimeout(() => { clearInterval(relogio); fim(); }, 600);
        })""")
        self.assertEqual(self.estados().count("aprovado"), 1)

    def test_mudou_com_a_tela_aberta_mostra_o_novo_e_nao_aprova(self):
        self.ir_para("X")
        estado = fila.ler(self.pasta)
        next(p for p in estado["posts"] if fila.rede_de(p) == "x")["partes"][0] = FURO
        fila.gravar(estado, self.pasta)
        self.pagina.click("[data-a=aprovar]")
        self.pagina.wait_for_function("document.querySelector('#aviso').textContent.includes('mudou')")
        self.assertEqual(self.pagina.text_content("[data-parte='0']"), FURO)
        self.assertIsNone(self.pagina.evaluate("window.furo ?? null"))
        self.assertEqual(set(self.estados()), {"rascunho"})

    def test_sem_internet_nao_aprova(self):
        self.contexto.set_offline(True)
        self.pagina.wait_for_selector("text=Sem internet")
        self.assertTrue(self.pagina.is_disabled("[data-a=aprovar]"))
        self.foto("sem-internet")

    def test_video_cresce_ao_tocar(self):
        video = self.pagina.locator("video")
        antes = video.bounding_box()["height"]
        video.evaluate("v => { v.muted = true; return v.play(); }")
        self.pagina.wait_for_selector("video.grande")
        self.assertGreater(video.bounding_box()["height"], antes * 1.5)
        self.foto("video-tocando")


class NoComputador(Tela):
    APARELHO = COMPUTADOR

    def test_lista_fica_ao_lado_do_item(self):
        lista, mesa = (self.pagina.locator(alvo).bounding_box() for alvo in (".tira", ".mesa"))
        self.assertEqual((round(lista["x"] + lista["width"]), lista["y"]), (round(mesa["x"]), mesa["y"]))
        self.assertIn("A sink on the space station", self.pagina.text_content(".tira"))
