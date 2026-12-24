import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from scripts.video.revisar import isolado
from scripts.video.revisar.test_navegador import gerar_pagina, sync_playwright

LAVISH = ["npx", "-y", "lavish-axi"]
ESPERA_S = 90
ESPERA_DO_LAVISH_MS = 2500


def porta_livre():
    with socket.socket() as soquete:
        soquete.bind(("127.0.0.1", 0))
        return soquete.getsockname()[1]


def ambiente(estado, porta):
    return {**os.environ, "LAVISH_AXI_PORT": str(porta), "LAVISH_AXI_STATE_DIR": str(estado), "LAVISH_AXI_NO_OPEN": "1",
            "LAVISH_AXI_IDLE_TIMEOUT_MS": "off", "LAVISH_AXI_DISCONNECT_GRACE_MS": "off", "LAVISH_AXI_TELEMETRY": "0"}


def abrir_no_lavish(html, env, porta):
    feito = subprocess.run([*LAVISH, str(html)], env=env, capture_output=True, text=True, timeout=ESPERA_S, check=False)
    achou = re.search(r"/session/([0-9a-f]+)", feito.stdout)
    return f"http://127.0.0.1:{porta}/session/{achou.group(1)}" if achou else None


def tem_a_pagina(quadro):
    try:
        return quadro.locator("#enviar").count() > 0
    except Exception:
        return False


def quadro_da_pagina(pagina):
    for _ in range(60):
        achados = [quadro for quadro in pagina.frames if tem_a_pagina(quadro)]
        if achados:
            return achados[0]
        time.sleep(0.5)
    raise AssertionError("a página revisar não apareceu dentro do Lavish")


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg") and shutil.which("npx"), "playwright, ffmpeg ou npx ausente: use o venv do vídeo")
class PaginaDentroDoLavish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.isolamento = isolado.Isolamento().iniciar()
        cls.pasta = tempfile.TemporaryDirectory()
        cls.estado = Path(cls.pasta.name) / "estado-do-lavish"
        cls.porta = porta_livre()
        cls.env = ambiente(cls.estado, cls.porta)
        cls.playwright = None
        try:
            site = gerar_pagina(cls.pasta.name)
            cls.url = abrir_no_lavish(site / "index.html", cls.env, cls.porta) if site else None
            if cls.url is None:
                raise unittest.SkipTest("sem vídeo de teste ou sem o lavish-axi")
            cls.playwright = sync_playwright().start()
            cls.navegador = cls.playwright.chromium.launch(args=["--no-sandbox"])
        except (unittest.SkipTest, Exception) as erro:
            cls.limpar()
            if isinstance(erro, unittest.SkipTest):
                raise
            raise unittest.SkipTest(f"sem Lavish ou navegador: {erro}") from erro

    @classmethod
    def limpar(cls):
        if cls.playwright:
            cls.playwright.stop()
        subprocess.run([*LAVISH, "stop"], env=cls.env, capture_output=True, timeout=ESPERA_S, check=False)
        cls.pasta.cleanup()
        return cls.isolamento.encerrar()

    @classmethod
    def tearDownClass(cls):
        cls.navegador.close()
        assert cls.limpar() == []

    def abrir(self):
        contexto = self.navegador.new_context(viewport={"width": 1500, "height": 950})
        self.addCleanup(contexto.close)
        pagina = contexto.new_page()
        pagina.set_default_timeout(8000)
        pagina.goto(self.url)
        quadro = quadro_da_pagina(pagina)
        quadro.wait_for_function("window.R && R.notas")
        return pagina, quadro

    def test_o_iframe_do_lavish_nao_tem_modais_e_bloqueia_o_localstorage(self):
        pagina, _ = self.abrir()
        sandbox = pagina.evaluate("document.querySelector('iframe').getAttribute('sandbox')")
        self.assertNotIn("allow-modals", sandbox)
        _, quadro = self.abrir()
        self.assertEqual(quadro.evaluate("(() => { try { localStorage.length; return 'liberado'; } catch (e) { return 'bloqueado'; } })()"), "bloqueado")

    def test_nota_digitada_sobrevive_ao_reload_dentro_do_lavish_e_o_selo_aparece(self):
        pagina, quadro = self.abrir()
        quadro.locator("body").click(position={"x": 5, "y": 5})
        quadro.locator("body").press("n")
        quadro.type("#editor-texto", "digitada dentro do Lavish")
        self.assertEqual(quadro.inner_text("#nao-enviadas"), "1 note not sent")
        quadro.wait_for_function("document.getElementById('salvo').textContent.includes('Lavish tab')")
        pagina.wait_for_timeout(ESPERA_DO_LAVISH_MS)
        pagina.reload()
        quadro = quadro_da_pagina(pagina)
        quadro.wait_for_function("window.R && R.notas && R.notas.todas().length === 1", timeout=30000)
        self.assertEqual(quadro.evaluate("R.notas.todas()[0].text"), "digitada dentro do Lavish")
        self.assertTrue(quadro.locator("#nao-enviadas").is_visible())
        self.assertEqual(quadro.inner_text("#nao-enviadas"), "1 note not sent")

    def test_depois_do_envio_o_selo_continua_apagado_ao_recarregar_dentro_do_lavish(self):
        pagina, quadro = self.abrir()
        quadro.locator("body").click(position={"x": 5, "y": 5})
        quadro.locator("body").press("n")
        quadro.type("#editor-texto", "nota enviada")
        quadro.press("#editor-texto", "Enter")
        quadro.click("#enviar")
        self.assertFalse(quadro.locator("#nao-enviadas").is_visible())
        pagina.wait_for_timeout(ESPERA_DO_LAVISH_MS)
        pagina.reload()
        quadro = quadro_da_pagina(pagina)
        quadro.wait_for_function("window.R && R.notas && R.notas.todas().length >= 1", timeout=30000)
        self.assertFalse(quadro.locator("#nao-enviadas").is_visible())

    def preparar_no_tempo(self, tempo):
        pagina, quadro = self.abrir()
        quadro.wait_for_function("document.getElementById('video-new').readyState >= 2")
        quadro.locator("body").click(position={"x": 5, "y": 5})
        quadro.evaluate(f"R.player.ir({tempo})")
        quadro.locator("body").press(">")
        return pagina, quadro

    def abrir_a_janela(self, pagina, acao):
        with pagina.expect_popup() as aberta:
            acao()
        janela = aberta.value
        janela.set_default_timeout(8000)
        janela.wait_for_function("window.R && document.querySelector('.app.grande') && document.getElementById('video-new').readyState >= 2")
        return janela

    def escrever(self, janela, texto):
        janela.keyboard.press("n")
        janela.wait_for_function("document.activeElement.id === 'editor-texto'")
        janela.keyboard.type(texto)

    def textos(self, quadro):
        return quadro.evaluate("R.notas.todas().map((n) => n.text)")

    def test_o_botao_abre_o_video_grande_no_mesmo_tempo_e_f_volta_com_tempo_velocidade_e_notas(self):
        pagina, quadro = self.preparar_no_tempo(1.5)
        antes = self.textos(quadro)
        self.assertFalse(quadro.evaluate("document.fullscreenEnabled"))
        janela = self.abrir_a_janela(pagina, lambda: quadro.click("#tela-cheia"))
        self.assertAlmostEqual(janela.evaluate("R.player.agora()"), 1.5, places=2)
        self.assertEqual(janela.inner_text("#velocidade"), "1.25x")
        self.assertTrue(quadro.locator("#fora").is_visible())
        janela.keyboard.press("ArrowRight")
        janela.wait_for_function("document.fullscreenElement !== null")
        largura, altura = janela.evaluate("[document.getElementById('tela').offsetWidth / innerWidth, document.getElementById('tela').offsetHeight / innerHeight]")
        self.assertGreater(max(largura, altura), 0.9)
        self.escrever(janela, "nota feita na tela cheia")
        janela.keyboard.press("Enter")
        janela.keyboard.press(">")
        with janela.expect_event("close"):
            janela.keyboard.press("f")
        quadro.locator("#fora").wait_for(state="hidden")
        self.assertAlmostEqual(quadro.evaluate("R.player.agora()"), 2.5, places=2)
        self.assertEqual(quadro.inner_text("#velocidade"), "1.5x")
        self.assertEqual(sorted(self.textos(quadro)), sorted([*antes, "nota feita na tela cheia"]))
        self.assertTrue(quadro.locator("#nao-enviadas").is_visible())

    def test_tocando_continua_tocando_e_o_primeiro_clique_so_poe_em_tela_cheia(self):
        pagina, quadro = self.preparar_no_tempo(0)
        quadro.locator("body").press("Space")
        janela = self.abrir_a_janela(pagina, lambda: quadro.click("#tela-cheia"))
        self.assertTrue(quadro.evaluate("document.getElementById('video-new').paused"))
        self.assertTrue(janela.evaluate("R.player.tocando()"))
        janela.click("#camada")
        janela.wait_for_function("document.fullscreenElement !== null && R.player.tocando()")

    def test_fechar_a_janela_no_meio_da_nota_nao_perde_o_texto_nem_o_tempo(self):
        pagina, quadro = self.preparar_no_tempo(1)
        janela = self.abrir_a_janela(pagina, lambda: quadro.locator("body").press("f"))
        janela.keyboard.press("ArrowRight")
        self.escrever(janela, "sem apertar enter")
        janela.close()
        quadro.locator("#fora").wait_for(state="hidden")
        self.assertIn("sem apertar enter", self.textos(quadro))
        self.assertAlmostEqual(quadro.evaluate("R.player.agora()"), 2, places=2)

    def test_a_nota_ja_guardada_sobrevive_a_recarregar_a_janela_grande(self):
        pagina, quadro = self.preparar_no_tempo(1)
        janela = self.abrir_a_janela(pagina, lambda: quadro.click("#tela-cheia"))
        self.escrever(janela, "antes de recarregar")
        janela.reload()
        janela.wait_for_function("window.R && document.querySelector('.app.grande')")
        self.assertIn("antes de recarregar", self.textos(janela))
        quadro.click("#trazer")
        self.assertFalse(quadro.locator("#fora").is_visible())
        self.assertIn("antes de recarregar", self.textos(quadro))

    def test_se_o_lavish_fechar_a_janela_grande_guarda_as_notas_e_mostra_como_enviar(self):
        pagina, quadro = self.preparar_no_tempo(1)
        janela = self.abrir_a_janela(pagina, lambda: quadro.click("#tela-cheia"))
        self.escrever(janela, "o lavish sumiu")
        janela.keyboard.press("Enter")
        pagina.close()
        janela.click("#enviar")
        self.assertIn("The Lavish page was closed", janela.inner_text("#aviso"))
        self.assertIn("o lavish sumiu", janela.input_value("#texto-saida"))

    def test_sem_janela_o_video_cresce_na_propria_pagina_e_f_volta(self):
        _, quadro = self.preparar_no_tempo(1)
        largura = quadro.evaluate("document.getElementById('tela').offsetWidth")
        quadro.evaluate("window.open = () => null")
        quadro.click("#tela-cheia")
        self.assertGreater(quadro.evaluate("document.getElementById('tela').offsetWidth"), largura)
        self.assertIn("Press F to go back", quadro.inner_text("#aviso"))
        quadro.locator("body").press("f")
        self.assertEqual(quadro.evaluate("document.getElementById('tela').offsetWidth"), largura)

    def test_a_velocidade_volta_ao_recarregar_dentro_do_lavish(self):
        pagina, quadro = self.abrir()
        quadro.wait_for_function("assentada", timeout=30000)
        quadro.click("#velocidade")
        quadro.click("[data-velocidade='1.75']")
        pagina.wait_for_timeout(ESPERA_DO_LAVISH_MS)
        pagina.reload()
        quadro = quadro_da_pagina(pagina)
        quadro.wait_for_function("window.R && R.player && R.player.velocidade() === 1.75", timeout=30000)
        self.assertEqual(quadro.evaluate("document.getElementById('video-new').playbackRate"), 1.75)

    def acelerar_pausado_na_janela(self):
        pagina, quadro = self.preparar_no_tempo(1)
        quadro.wait_for_function("assentada", timeout=30000)
        janela = self.abrir_a_janela(pagina, lambda: quadro.click("#tela-cheia"))
        janela.click("#velocidade")
        janela.click("[data-velocidade='1.75']")
        self.assertFalse(janela.evaluate("R.player.tocando()"))
        return pagina, quadro, janela

    def conferir_velocidade_ao_voltar_e_recarregar(self, pagina, quadro):
        quadro.locator("#fora").wait_for(state="hidden")
        self.assertEqual(quadro.inner_text("#velocidade"), "1.75x")
        pagina.wait_for_timeout(ESPERA_DO_LAVISH_MS)
        pagina.reload()
        quadro = quadro_da_pagina(pagina)
        quadro.wait_for_function("window.R && R.player && assentada", timeout=30000)
        self.assertEqual(quadro.inner_text("#velocidade"), "1.75x")

    def test_a_velocidade_mudada_na_janela_grande_fica_ao_voltar_com_f_e_recarregar(self):
        pagina, quadro, janela = self.acelerar_pausado_na_janela()
        with janela.expect_event("close"):
            janela.keyboard.press("f")
        self.conferir_velocidade_ao_voltar_e_recarregar(pagina, quadro)

    def test_a_velocidade_mudada_com_o_video_pausado_fica_ao_fechar_pelo_x(self):
        pagina, quadro, janela = self.acelerar_pausado_na_janela()
        janela.close()
        self.conferir_velocidade_ao_voltar_e_recarregar(pagina, quadro)

    def test_a_velocidade_mudada_com_o_video_pausado_fica_ao_recarregar_a_janela_e_trazer_de_volta(self):
        pagina, quadro, janela = self.acelerar_pausado_na_janela()
        janela.reload()
        janela.wait_for_function("window.R && document.querySelector('.app.grande')")
        self.assertEqual(janela.inner_text("#velocidade"), "1.75x")
        quadro.click("#trazer")
        self.conferir_velocidade_ao_voltar_e_recarregar(pagina, quadro)


if __name__ == "__main__":
    unittest.main()
