import glob
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

try:
    from scripts.video.prototipo_treino3 import ouvir, servidor
except ImportError:
    ouvir = servidor = None

SAIDA = Path(os.environ.get("TREINO_V3_SAIDA", "/tmp/protos-web/treino-v3"))
TELA = {"width": 1920, "height": 1080}
MICROFONE = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"]


def chromium():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@unittest.skipUnless(ouvir and chromium() and (SAIDA / "dados.js").exists(), "precisa do Pillow, do Playwright, do Chromium e da página montada (VPS)")
class NoNavegador(unittest.TestCase):
    def test_microfone_falso_grava_manda_ao_servidor_e_pinta_o_resultado(self):
        with tempfile.TemporaryDirectory() as nome:
            pasta = Path(nome)
            fila = ouvir.Fila(pasta / "tentativas.jsonl", carregar=lambda threads: "motor", ouvir_uma=lambda motor, pedido: ouvir.comparar(pedido["esperadas"], []))
            fila.ligar()
            http = servidor.criar(0, SAIDA, pasta, fila)
            threading.Thread(target=http.serve_forever, daemon=True).start()
            try:
                with chromium()() as p:
                    navegador = p.chromium.launch(args=MICROFONE)
                    pagina = navegador.new_context(viewport=TELA, permissions=["microphone"]).new_page()
                    pagina.goto(f"http://127.0.0.1:{http.server_address[1]}/index.html")
                    pagina.click("#gravar")
                    pagina.wait_for_timeout(2500)
                    pagina.keyboard.press("r")
                    pagina.wait_for_selector("#take:not([hidden])", timeout=30000)
                    pagina.wait_for_selector(".ouvi-faltou", timeout=30000)
                    navegador.close()
            finally:
                http.shutdown()
            self.assertEqual(len(glob.glob(str(pasta / "gravacoes" / "*.webm"))), 1)
            linha = json.loads((pasta / "tentativas.jsonl").read_text("utf-8"))
            self.assertGreater(linha["conta"]["faltou"], 0)


if __name__ == "__main__":
    unittest.main()
