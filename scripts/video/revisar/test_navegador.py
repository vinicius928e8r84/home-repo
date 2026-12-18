import contextlib
import functools
import http.server
import io
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from scripts.video.revisar import uso

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

LARGURA, ALTURA, FPS, SEGUNDOS = 320, 180, 30, 4


def video_sintetico(destino):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={LARGURA}x{ALTURA}:rate={FPS}:duration={SEGUNDOS}", "-c:v", "libvpx", "-b:v", "200k", str(destino)]
    return subprocess.run(cmd, check=False).returncode == 0


class Quieto(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *argumentos):
        return None

    def send_head(self):
        pedido = self.headers.get("Range")
        caminho = Path(self.translate_path(self.path))
        if not pedido or not caminho.is_file():
            return super().send_head()
        tamanho = caminho.stat().st_size
        inicio, _, fim = pedido.replace("bytes=", "").partition("-")
        de = int(inicio or 0)
        ate = int(fim) if fim else tamanho - 1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(str(caminho)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {de}-{ate}/{tamanho}")
        self.send_header("Content-Length", str(ate - de + 1))
        self.end_headers()
        with open(caminho, "rb") as arquivo:
            arquivo.seek(de)
            return io.BytesIO(arquivo.read(ate - de + 1))

    def copyfile(self, origem, destino):
        destino.write(origem.read())


def servir(pasta):
    manipulador = functools.partial(Quieto, directory=str(pasta))
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), manipulador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


def gerar_pagina(pasta):
    novo, antes = Path(pasta) / "parte-1-v2.webm", Path(pasta) / "parte-1-v1.webm"
    if not video_sintetico(novo):
        return None
    shutil.copyfile(novo, antes)
    (Path(pasta) / "ouvido.json").write_text('[{"w": "hello", "s": 0.5, "e": 1.0}]', encoding="utf-8")
    saida = Path(pasta) / "site"
    with contextlib.redirect_stdout(io.StringIO()):
        codigo = uso.main([str(novo), "--antes", str(antes), "--palavras", str(Path(pasta) / "ouvido.json"), "--pasta", str(saida), "--sem-abrir"])
    return saida if codigo == 0 else None



@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "playwright ou ffmpeg ausente: use o venv do vídeo")
class PaginaNoNavegador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        cls.site = gerar_pagina(cls.pasta.name)
        if cls.site is None:
            cls.pasta.cleanup()
            raise unittest.SkipTest("o ffmpeg não gerou o vídeo de teste")
        cls.servidor = servir(cls.site)
        cls.url = f"http://127.0.0.1:{cls.servidor.server_address[1]}/index.html"
        cls.playwright = sync_playwright().start()
        try:
            cls.navegador = cls.playwright.chromium.launch(args=["--no-sandbox"])
        except Exception as erro:
            cls.playwright.stop()
            cls.servidor.shutdown()
            cls.pasta.cleanup()
            raise unittest.SkipTest(f"sem navegador: {erro}") from erro

    @classmethod
    def tearDownClass(cls):
        cls.navegador.close()
        cls.playwright.stop()
        cls.servidor.shutdown()
        cls.pasta.cleanup()

    def setUp(self):
        self.contexto = self.navegador.new_context(viewport={"width": 1400, "height": 900})
        self.addCleanup(self.contexto.close)
        self.pagina = self.contexto.new_page()
        self.pagina.set_default_timeout(4000)
        self.pagina.add_init_script("window.lavish = {queuePrompt() {}, sendQueuedPrompts() {}}")
        self.pagina.goto(self.url)
        self.pagina.wait_for_function("document.getElementById('video-new').readyState >= 2 && document.getElementById('video-old').readyState >= 2")

    def ir_ao_quadro(self, quadro):
        self.pagina.evaluate(f"R.player.ir(({quadro} + 0.5) / {FPS})")
        self.pagina.wait_for_function(f"R.quadroDe(R.player.agora()) === {quadro}")

    def arrastar(self, de, ate):
        caixa = self.pagina.locator("#camada").bounding_box()
        pontos = [(caixa["x"] + caixa["width"] * f[0], caixa["y"] + caixa["height"] * f[1]) for f in (de, ate)]
        self.pagina.mouse.move(*pontos[0])
        self.pagina.mouse.down()
        self.pagina.mouse.move((pontos[0][0] + pontos[1][0]) / 2, (pontos[0][1] + pontos[1][1]) / 2)
        self.pagina.mouse.move(*pontos[1])
        self.pagina.mouse.up()

    def escrever_nota(self, texto, tipo="fix"):
        self.pagina.fill("#editor-texto", texto)
        self.pagina.check(f"input[name=tipo][value={tipo}]", force=True)
        self.pagina.press("#editor-texto", "Enter")

    def guardadas(self):
        return json.loads(self.pagina.evaluate("localStorage.getItem(R.dados.chave)"))["notas"]

    def test_nota_com_caixa_quadro_tipo_e_envio(self):
        self.ir_ao_quadro(45)
        self.arrastar((0.25, 0.25), (0.75, 0.5))
        self.assertIn("box at 25%, 25%", self.pagina.inner_text("#anexo-caixa"))
        self.escrever_nota("o rosto some", "taste")
        nota = self.guardadas()[0]
        self.assertEqual(nota["kind"], "taste")
        self.assertEqual(nota["box"], [0.25, 0.25, 0.5, 0.25])
        self.assertAlmostEqual(nota["t"], 45.5 / FPS, places=2)
        self.pagina.click("#enviar")
        texto = self.pagina.input_value("#texto-saida")
        enviado = json.loads(texto.split("```json\n")[1].split("\n```")[0])["notes"][0]
        self.assertEqual((enviado["frame"], enviado["kind"]), (45, "taste"))
        self.assertEqual(enviado["box"], {"x": 0.25, "y": 0.25, "w": 0.5, "h": 0.25})
        self.assertIn("(frame 45)", texto)
        self.assertIn("TASTE", texto)

    def test_quadro_a_quadro_bate_com_o_numero_da_nota(self):
        self.ir_ao_quadro(10)
        self.pagina.keyboard.press(".")
        self.pagina.wait_for_function("R.quadroDe(R.player.agora()) === 11")
        self.pagina.keyboard.press("n")
        self.assertIn("frame 11", self.pagina.inner_text("#editor-titulo"))

    def test_as_notas_voltam_depois_de_recarregar(self):
        self.pagina.keyboard.press("n")
        self.escrever_nota("fica depois do reload")
        self.pagina.reload()
        self.pagina.wait_for_function("R.notas.todas().length === 1")
        self.assertEqual(self.pagina.evaluate("R.notas.todas()[0].text"), "fica depois do reload")

    def test_a_tecla_n_abre_a_nota(self):
        self.assertTrue(self.pagina.locator("#editor").is_hidden())
        self.pagina.keyboard.press("n")
        self.assertTrue(self.pagina.locator("#editor").is_visible())

    def test_trocar_para_a_versao_antiga_nao_volta_ao_zero(self):
        self.ir_ao_quadro(60)
        self.pagina.keyboard.press("o")
        self.pagina.wait_for_function("R.player.versao() === 'old'")
        self.pagina.wait_for_timeout(300)
        self.assertEqual(self.pagina.evaluate("R.quadroDe(R.player.agora())"), 60)
        self.pagina.keyboard.press("o")
        self.pagina.wait_for_function("R.player.versao() === 'new'")
        self.assertEqual(self.pagina.evaluate("R.quadroDe(R.player.agora())"), 60)

    def test_o_arrasto_sem_nota_aberta_abre_a_nota_com_a_caixa(self):
        self.arrastar((0.1, 0.1), (0.4, 0.6))
        self.assertTrue(self.pagina.locator("#editor").is_visible())
        self.assertEqual(self.pagina.evaluate("R.editor.rascunho().box"), [0.1, 0.1, 0.3, 0.5])

    def test_fechar_com_notas_nao_enviadas_avisa_e_depois_do_envio_nao(self):
        self.pagina.keyboard.press("n")
        self.escrever_nota("uma nota")
        self.assertTrue(self.pagina.evaluate("(() => { const e = new Event('beforeunload', {cancelable: true}); window.dispatchEvent(e); return e.defaultPrevented; })()"))
        self.pagina.click("#enviar")
        self.assertFalse(self.pagina.evaluate("(() => { const e = new Event('beforeunload', {cancelable: true}); window.dispatchEvent(e); return e.defaultPrevented; })()"))
        self.assertIn("Closing the tab loses", self.pagina.inner_text("#aviso-fechar"))


if __name__ == "__main__":
    unittest.main()
