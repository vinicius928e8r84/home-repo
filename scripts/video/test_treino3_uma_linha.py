import functools
import http.server
import threading
import unittest

import os
from pathlib import Path

SAIDA = Path(os.environ.get("TREINO_V3_SAIDA", "/tmp/protos-web/treino-v3"))
TELA = {"width": 1920, "height": 1080}


def chromium():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


PROBLEMAS = """() => {
  const T = window.TREINO, c = T.cenas[0], out = [];
  const frases = c.pontos.flatMap((p) => p.frases);
  const linha = document.querySelector("#legenda .linha");
  for (const f of frases) {
    const textos = f.itens.filter((x) => "t" in x).map((x) => x.t);
    const lista = window.Legenda.pedacos(f, textos);
    const dentro = lista.reduce((n, p) => n + p.ate - p.de, 0);
    if (dentro !== textos.length) out.push(f.id + ": pedaços não cobrem a frase");
    for (const p of lista) {
      window.Legenda.mostrar(f, textos, p.de);
      const px = parseFloat(getComputedStyle(linha).fontSize);
      const altura = linha.getBoundingClientRect().height - 16;
      if (px < window.Legenda.MIN_PX) out.push(f.id + ": fonte " + px);
      if (linha.scrollWidth > linha.clientWidth) out.push(f.id + ": estoura a largura");
      if (getComputedStyle(linha).whiteSpace !== "nowrap" || altura > px * 1.5) out.push(f.id + ": quebra em mais de uma linha");
    }
  }
  return { out, total: frases.length, largura: linha.clientWidth };
}"""


@unittest.skipUnless(chromium() and (SAIDA / "dados.js").exists(), "precisa do Playwright, do Chromium e da página montada (VPS)")
class FraseEmUmaLinha(unittest.TestCase):
    def setUp(self):
        gerente = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SAIDA))
        gerente.log_message = lambda *a: None
        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gerente)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.shutdown)
        self.p = chromium()().start()
        self.addCleanup(self.p.stop)
        self.pagina = self.p.chromium.launch().new_page(viewport=TELA)
        self.pagina.goto(f"http://127.0.0.1:{self.http.server_address[1]}/index.html")
        self.pagina.wait_for_timeout(1000)

    def estilo(self, css):
        self.pagina.add_style_tag(content=css)

    def test_toda_frase_da_cena_9_cabe_em_uma_linha_legivel_a_1920(self):
        r = self.pagina.evaluate(PROBLEMAS)
        self.assertEqual(r["out"], [])
        self.assertGreaterEqual(r["total"], 8)
        self.assertGreater(r["largura"], 1400)

    def test_mutante_fonte_abaixo_de_22px_reprova(self):
        self.estilo("#legenda .linha { font-size: 18px !important; }")
        self.assertTrue(any("fonte" in x for x in self.pagina.evaluate(PROBLEMAS)["out"]))

    def test_mutante_linha_que_quebra_reprova(self):
        self.estilo("#legenda .linha { white-space: normal !important; }")
        self.assertTrue(any("quebra" in x for x in self.pagina.evaluate(PROBLEMAS)["out"]))

    def test_mutante_pedaco_sem_corte_estoura_a_largura(self):
        self.pagina.evaluate("() => { window.Legenda.pedacos = (f, t) => [{ de: 0, ate: t.length }]; }")
        self.assertTrue(any("estoura" in x for x in self.pagina.evaluate(PROBLEMAS)["out"]))
