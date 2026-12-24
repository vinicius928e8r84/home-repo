import contextlib
import functools
import glob
import http.server
import os
import threading
from urllib.parse import quote

from scripts.video.votar_regras import CELULAR_PX, ErroDeClique, ITENS, OPCAO, RESUMO, faltas_no_celular

ESPERA_MS = 3000
ESPERA_CURTA_MS = 1000
ASSENTAMENTO_MS = 150
NUCLEOS = 2
ARGUMENTOS = ["--disable-gpu", "--disable-dev-shm-usage", "--renderer-process-limit=2"]
CHROMIUM = os.path.join("~", ".cache", "ms-playwright", "chromium-*", "chrome-linux64", "chrome")
INSTALAR = "/home/factory/video-venv/bin/pip install playwright==1.63.0"
PRONTAS = "els => els.map(e => e.checkVisibility({ visibilityProperty: true }) && !e.disabled)"
LER_TEXTO = "e => (typeof e.value === 'string' && e.value) ? e.value : (e.innerText || e.textContent || '')"
SOBRA = """() => {
  const largura = document.documentElement.clientWidth, sobra = document.documentElement.scrollWidth - largura;
  const fora = [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > largura + 1);
  const e = fora.sort((a, b) => b.getBoundingClientRect().right - a.getBoundingClientRect().right)[0];
  return [sobra, e ? e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + [...e.classList].map(c => '.' + c).join('') : ''];
}"""
SEM_ESCRITA = ("GET", "HEAD", "OPTIONS")


class AmbienteSemNavegador(Exception):
    pass


def achar_chromium():
    do_ambiente = os.environ.get("VOTAR_CHROMIUM")
    if do_ambiente:
        return do_ambiente
    achados = sorted(glob.glob(os.path.expanduser(CHROMIUM)), key=lambda c: int(c.split("chromium-")[1].split(os.sep)[0]))
    if not achados:
        raise AmbienteSemNavegador("nenhum Chromium em ~/.cache/ms-playwright/chromium-*/ (ou aponte VOTAR_CHROMIUM para o executável)")
    return achados[-1]


def limitar_a_dois_nucleos():
    if hasattr(os, "sched_setaffinity"):
        nucleos = sorted(os.sched_getaffinity(0))[:NUCLEOS]
        os.sched_setaffinity(0, set(nucleos))


class Servidor:
    def __init__(self, pasta):
        quieto = type("Quieto", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *_: None})
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(quieto, directory=pasta))
        self.fio = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.fio.start()
        return f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def __exit__(self, *_):
        self.httpd.shutdown()
        self.httpd.server_close()


@contextlib.contextmanager
def endereco_da_pagina(origem):
    if origem.startswith(("http://", "https://")):
        yield origem
        return
    if os.path.isdir(origem):
        pasta, arquivo = origem, "index.html"
    elif os.path.isfile(origem):
        pasta, arquivo = os.path.dirname(os.path.abspath(origem)), os.path.basename(origem)
    else:
        raise FileNotFoundError(f"{origem} não é URL, pasta nem arquivo")
    if not os.path.isfile(os.path.join(pasta, arquivo)):
        raise FileNotFoundError(f"{pasta} não tem {arquivo}")
    with Servidor(pasta) as base:
        yield f"{base}/{quote(arquivo)}"


class AlvoPlaywright:
    def __init__(self, pagina):
        self.pagina = pagina

    def esperar_visivel(self, seletor, ms):
        try:
            self.pagina.locator(seletor).first.wait_for(state="visible", timeout=ms)
        except Exception:
            return False
        return True

    def itens_bruto(self):
        return self.pagina.locator(f"[{ITENS}]").first.get_attribute(ITENS) if self.contar(ITENS) else None

    def contar(self, atributo):
        return self.pagina.locator(f"[{atributo}]").count()

    def atributos_de(self, atributo):
        achados = self.pagina.locator(f"[{atributo}]")
        return achados.first.evaluate("e => Object.fromEntries(Array.from(e.attributes, a => [a.name, a.value]))") if achados.count() else None

    def prontas(self):
        todas = self.pagina.locator(f"[{OPCAO}]")
        estados = todas.evaluate_all(PRONTAS)
        return [todas.nth(i) for i, pronta in enumerate(estados) if pronta]

    def opcoes_prontas(self):
        self.esperar_visivel(f"[{OPCAO}]", ESPERA_MS)
        self.pagina.wait_for_timeout(ASSENTAMENTO_MS)
        return len(self.prontas())

    def votar(self, indice):
        alvo = self.prontas()[indice]
        valor = alvo.get_attribute(OPCAO)
        try:
            alvo.click(timeout=ESPERA_MS)
        except Exception as erro:
            raise ErroDeClique(str(erro).splitlines()[0]) from erro
        self.pagina.wait_for_timeout(ASSENTAMENTO_MS)
        return valor

    def clicar_se_pronto(self, atributo):
        controle = self.pagina.locator(f"[{atributo}]")
        if not controle.count():
            return False
        alvo = controle.first
        for _ in range(ESPERA_CURTA_MS // ASSENTAMENTO_MS):
            if alvo.is_visible() and alvo.is_enabled():
                alvo.click(timeout=ESPERA_MS)
                self.pagina.wait_for_timeout(ASSENTAMENTO_MS)
                return True
            self.pagina.wait_for_timeout(ASSENTAMENTO_MS)
        return False

    def resumo(self):
        self.esperar_visivel(f"[{RESUMO}]", ESPERA_MS)
        self.pagina.wait_for_timeout(ASSENTAMENTO_MS)
        return self.resumo_agora()

    def resumo_agora(self):
        alvo = self.pagina.locator(f"[{RESUMO}]").first
        return alvo.is_visible(), alvo.evaluate(LER_TEXTO)


def sem_escrita(rota, escritas):
    if rota.request.method in SEM_ESCRITA:
        rota.continue_()
        return
    escritas.append(f"{rota.request.method} {rota.request.url}")
    rota.fulfill(status=200, content_type="application/json", body="{}")


def abrir_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as erro:
        raise AmbienteSemNavegador(f"o Playwright de Python não está instalado: {INSTALAR}") from erro
    return sync_playwright()


def escrita_permitida(origem):
    return origem.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]"))


def no_celular(navegador, url):
    erros = []
    contexto = navegador.new_context(viewport={"width": CELULAR_PX, "height": 844})
    contexto.route("**/*", lambda rota: sem_escrita(rota, []))
    pagina = contexto.new_page()
    pagina.on("dialog", lambda dialogo: dialogo.dismiss())
    pagina.on("pageerror", lambda erro: erros.append(str(erro).splitlines()[0]))
    pagina.goto(url, wait_until="load", timeout=ESPERA_MS * 5)
    pagina.wait_for_timeout(ESPERA_CURTA_MS)
    sobra, culpado = pagina.evaluate(SOBRA)
    return faltas_no_celular(sobra, culpado, erros)


def com_pagina(url, funcao, barrar_escrita=True):
    escritas = []
    executavel = achar_chromium()
    limitar_a_dois_nucleos()
    with abrir_playwright() as pw:
        navegador = pw.chromium.launch(executable_path=executavel, headless=True, args=ARGUMENTOS)
        try:
            contexto = navegador.new_context()
            if barrar_escrita:
                contexto.route("**/*", lambda rota: sem_escrita(rota, escritas))
            pagina = contexto.new_page()
            pagina.on("dialog", lambda dialogo: dialogo.dismiss())
            pagina.goto(url, wait_until="load", timeout=ESPERA_MS * 5)
            resultado = funcao(AlvoPlaywright(pagina))
            resultado["problemas"] = resultado["problemas"] + no_celular(navegador, url)
        finally:
            navegador.close()
    resultado["escritas_barradas"] = escritas
    return resultado
