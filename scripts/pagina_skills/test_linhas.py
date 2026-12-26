import json
import tempfile
import threading
import unittest
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from .servidor import Servidor, montar_recepcao

LARGURAS = (360, 375, 390, 412, 768, 1024, 1366, 1440, 1920)
MAXIMO = 2
MAXIMO_COMANDO = 4
ERROS = ("email", "limit", "trap", "save", "outro")
MEDIR = """() => {
  const linhas = no => {
    const area = document.createRange();
    const letras = document.createTreeWalker(no, NodeFilter.SHOW_TEXT), caixas = [];
    while (letras.nextNode()) { area.selectNodeContents(letras.currentNode); caixas.push(...area.getClientRects()); }
    let fundo = -Infinity, total = 0;
    for (const r of caixas.filter(r => r.width > 0).sort((a, b) => a.top - b.top)) {
      if ((r.top + r.bottom) / 2 > fundo) { total += 1; fundo = r.bottom; }
    }
    return total;
  };
  return [...document.querySelectorAll('h1, h2, p, li, label, .linha button, .comando code')]
    .filter(no => no.offsetParent && no.textContent.trim() && !no.closest('.aviso, .armadilha'))
    .map(no => [linhas(no), no.matches('.comando code'), no.textContent.trim().replace(/\\s+/g, ' ')]);
}"""


def responder(erro):
    corpo = json.dumps({"error": erro})
    return lambda rota: rota.fulfill(body=corpo)


@unittest.skipIf(sync_playwright is None, "sem playwright")
class Linhas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pasta = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        (pasta / "foto.jpg").touch()
        cls.servidor = Servidor(0, montar_recepcao(pasta, falsa=True), pasta / "foto.jpg")
        cls.addClassCleanup(cls.servidor.server_close)
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.servidor.shutdown)
        cls.base = f"http://127.0.0.1:{cls.servidor.server_port}"
        cls.navegador = cls.enterClassContext(sync_playwright()).chromium.launch()
        cls.addClassCleanup(cls.navegador.close)

    def conferir(self, pagina, tela):
        pagina.evaluate("document.fonts.ready")
        medidas = pagina.evaluate(MEDIR)
        self.assertGreater(len(medidas), 5)
        for linhas, comando, texto in medidas:
            with self.subTest(largura=pagina.viewport_size["width"], tela=tela, texto=texto):
                self.assertLessEqual(linhas, MAXIMO_COMANDO if comando else MAXIMO)
        self.assertLessEqual(
            pagina.evaluate("document.documentElement.scrollWidth"), pagina.viewport_size["width"]
        )

    def enviar(self, pagina, email):
        pagina.locator("#email").fill(email)
        pagina.locator(".linha button").click()

    def conferir_erros(self, pagina):
        self.enviar(pagina, "")
        self.conferir(pagina, "erro vazio")
        for erro in ERROS:
            pagina.route("**/subscribe", responder(erro))
            antes = pagina.locator("#erro").text_content()
            self.enviar(pagina, "ana@example.com")
            pagina.wait_for_function("antes => ![antes, ''].includes(erro.textContent)", arg=antes)
            self.conferir(pagina, f"erro {erro}")
        pagina.route("**/subscribe", lambda rota: rota.abort())
        self.enviar(pagina, "ana@example.com")
        pagina.wait_for_function("erro.textContent.includes('no answer')")
        self.conferir(pagina, "erro rede")
        pagina.unroute_all()

    def test_frases_em_duas_linhas_e_comandos_em_quatro(self):
        for largura in LARGURAS:
            pagina = self.navegador.new_page(viewport={"width": largura, "height": 900})
            pagina.goto(f"{self.base}/skills", wait_until="networkidle")
            self.conferir(pagina, "antes do email")
            self.conferir_erros(pagina)
            self.servidor.recepcao.limite.visitas.clear()
            self.enviar(pagina, "ana@example.com")
            pagina.locator(".entrega").wait_for()
            self.conferir(pagina, "depois do email")
            pagina.goto(f"{self.base}/skills/privacy", wait_until="networkidle")
            self.conferir(pagina, "privacidade")
            pagina.goto(f"{self.base}/skills/confirmed", wait_until="networkidle")
            self.conferir(pagina, "confirmado")
            pagina.close()

    def test_confirmado_entrega_o_mesmo_que_a_pagina(self):
        pagina = self.navegador.new_context(permissions=["clipboard-read", "clipboard-write"]).new_page()
        pagina.goto(f"{self.base}/skills", wait_until="networkidle")
        self.enviar(pagina, "bia@example.com")
        pagina.locator(".entrega").wait_for()
        entregue = self.entrega(pagina)
        pagina.goto(f"{self.base}/skills/confirmed", wait_until="networkidle")
        self.assertEqual(self.entrega(pagina), entregue)

    def entrega(self, pagina):
        copiados = []
        for botao in pagina.locator(".comando button").all():
            botao.click()
            pagina.locator(".aviso", has_text="Copied").wait_for(state="attached")
            copiados.append(pagina.evaluate("navigator.clipboard.readText()"))
            pagina.wait_for_function("!document.querySelector('.aviso').textContent")
        links = pagina.locator(".links a").evaluate_all("todos => todos.map(a => [a.href, a.textContent])")
        return copiados, links

    def test_sem_javascript(self):
        contexto = self.navegador.new_context()
        for largura in LARGURAS:
            pagina = contexto.new_page()
            pagina.set_viewport_size({"width": largura, "height": 900})
            pagina.goto(f"{self.base}/skills", wait_until="networkidle")
            pagina.evaluate("(n => { n.outerHTML = n.textContent })(document.querySelector('noscript'))")
            pagina.locator("form > p.erro", has_text="needs JavaScript").wait_for()
            self.conferir(pagina, "sem JavaScript")
            pagina.close()
