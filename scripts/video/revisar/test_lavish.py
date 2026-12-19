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


if __name__ == "__main__":
    unittest.main()
