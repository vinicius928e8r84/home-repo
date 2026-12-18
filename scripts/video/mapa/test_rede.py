import tempfile
import unittest
from pathlib import Path

from scripts.video.mapa import desenho, fotos

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def pedidos_fora(pasta, quadro):
    servidor, fora = fotos.servir(pasta), []
    with sync_playwright() as p:
        navegador = p.chromium.launch(args=["--no-sandbox"])
        pagina = navegador.new_page(viewport={"width": quadro["largura"], "height": quadro["altura"]})
        local = f"http://127.0.0.1:{servidor.server_address[1]}/"
        pagina.on("request", lambda r: fora.append(r.url) if not r.url.startswith(("data:", local, "blob:" + local)) else None)
        pagina.goto(local + "index.html")
        pagina.evaluate("window.pronto")
        pagina.evaluate("document.fonts.ready.then(() => true)")
        pagina.wait_for_timeout(2500)
        pagina.evaluate("window.medir(['x'], 24)")
        pagina.wait_for_timeout(1500)
        navegador.close()
    servidor.shutdown()
    return sorted(set(fora))


class Fonte(unittest.TestCase):
    def test_a_pagina_passa_os_assets_do_pacote_ao_tldraw(self):
        pagina = (fotos.TLDRAW / "pagina.jsx").read_text(encoding="utf-8")
        self.assertIn("import { getAssetUrlsByImport } from '@tldraw/assets/imports'", pagina)
        self.assertIn("assetUrls={getAssetUrlsByImport()}", pagina)

    def test_o_empacotamento_embute_png_e_copia_json(self):
        self.assertIn("--loader:.png=dataurl", fotos.CARREGADORES)
        self.assertIn("--loader:.json=file", fotos.CARREGADORES)


@unittest.skipUnless(sync_playwright, "playwright não instalado: use o venv do vídeo")
class SemRede(unittest.TestCase):
    def test_a_pagina_montada_nao_pede_nada_fora_do_servidor_local(self):
        trabalho = Path(tempfile.gettempdir()) / "mapa-teste-rede"
        fora = pedidos_fora(fotos.empacotar(trabalho), desenho.estilo()["quadro"])
        self.assertEqual(fora, [], f"{len(fora)} pedido(s) à rede, ex.: {fora[:3]}")


if __name__ == "__main__":
    unittest.main()
