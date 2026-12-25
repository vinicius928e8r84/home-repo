import contextlib
import functools
import glob
import http.server
import os
import threading
from urllib.parse import quote

from scripts.video.votar_regras import CELULAR_PX, FOLGA_PX, ErroDeClique, ITENS, OPCAO, RESUMO, faltas_no_celular

ESPERA_MS = 3000
ESPERA_CURTA_MS = 1000
ASSENTAMENTO_MS = 150
NUCLEOS = 2
ARGUMENTOS = ["--disable-gpu", "--disable-dev-shm-usage", "--renderer-process-limit=2"]
CHROMIUM = os.path.join("~", ".cache", "ms-playwright", "chromium-*", "chrome-linux64", "chrome")
INSTALAR = os.path.expanduser("~/video-venv/bin/pip install playwright==1.63.0")
PRONTAS = "els => els.map(e => e.checkVisibility({ visibilityProperty: true }) && !e.disabled)"
LER_TEXTO = "e => (typeof e.value === 'string' && e.value) ? e.value : (e.innerText || e.textContent || '')"
MEDIR_A_TELA = """folga => {
  const largura = document.documentElement.clientWidth;
  const nome = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + [...e.classList].map(c => '.' + c).join('');
  const direita = e => e.getBoundingClientRect().right;
  const fora = [...document.querySelectorAll('body *')].filter(e => direita(e) > largura + 1).sort((a, b) => direita(b) - direita(a))[0];
  const html = document.documentElement, daTela = a => a === html || (a === document.body && getComputedStyle(html).overflowX === 'visible');
  const fimDoConteudo = (e, lado) => {
    if (e.matches(lado === 'right' ? 'button, input, select, textarea, img, video, canvas' : 'button, input, select, textarea')) return e.getBoundingClientRect()[lado];
    const textos = [...e.childNodes].filter(n => n.nodeType === 3 && n.data.trim());
    return Math.max(0, ...textos.map(n => { const r = document.createRange(); r.selectNodeContents(n); return r.getBoundingClientRect()[lado]; }));
  };
  const deProposito = estilo => estilo.position === 'fixed' || estilo.transform !== 'none' || estilo.textOverflow === 'ellipsis' || estilo.clipPath !== 'none';
  const recolhido = (a, estilo) => estilo.webkitLineClamp !== 'none' || (!daTela(a) && estilo.display !== 'inline' && a.clientHeight <= folga);
  const cortadoNo = (e, lado, eixo, tela) => {
    let fim = fimDoConteudo(e, lado), solto = false;
    if (!fim) return false;
    for (let a = e; a; a = a.parentElement) {
      const estilo = getComputedStyle(a), borda = daTela(a) ? tela : a.getBoundingClientRect()[lado], corte = estilo[eixo];
      if (deProposito(estilo)) return false;
      if (solto && estilo.position === 'static' && !daTela(a)) continue;
      solto = estilo.position === 'absolute';
      if (['auto', 'scroll'].includes(corte)) fim = daTela(a) ? 0 : Math.min(fim, borda);
      else if (['hidden', 'clip'].includes(corte)) {
        if (eixo === 'overflowY' && recolhido(a, estilo)) return false;
        if (fim > borda + folga) return true;
      }
    }
    return false;
  };
  const cortado = e => e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && (cortadoNo(e, 'right', 'overflowX', largura) || cortadoNo(e, 'bottom', 'overflowY', html.clientHeight));
  const culpado = [...document.querySelectorAll('body *')].find(cortado);
  return { largura, sobra: document.documentElement.scrollWidth - largura, culpado: fora ? nome(fora) : '', cortado: culpado ? nome(culpado) : '' };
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
        self.telas = []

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

    def valores(self, atributo):
        return self.pagina.locator(f"[{atributo}]").evaluate_all("(es, a) => es.map(e => e.getAttribute(a))", atributo)

    def visivel_e_texto(self, atributo):
        achado = self.pagina.locator(f"[{atributo}]").first
        return achado.is_visible(), achado.inner_text()

    def prontas(self):
        todas = self.pagina.locator(f"[{OPCAO}]")
        estados = todas.evaluate_all(PRONTAS)
        return [todas.nth(i) for i, pronta in enumerate(estados) if pronta]

    def opcoes_prontas(self):
        self.esperar_visivel(f"[{OPCAO}]", ESPERA_MS)
        self.pagina.wait_for_timeout(ASSENTAMENTO_MS)
        prontas = self.prontas()
        self.telas.append({
            "botoes": [(p.get_attribute(OPCAO), p.evaluate("e => e.outerHTML")) for p in prontas],
            "texto": self.pagina.content() + "\n" + self.pagina.inner_text("body"),
        })
        return len(prontas)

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


def opcoes_ao_abrir(pagina):
    pagina.wait_for_timeout(ESPERA_CURTA_MS)
    return len(AlvoPlaywright(pagina).prontas())


def no_celular(navegador, url, opcoes_no_computador):
    erros, escritas = [], []
    contexto = navegador.new_context(viewport={"width": CELULAR_PX, "height": 844}, is_mobile=True, has_touch=True)
    contexto.route("**/*", lambda rota: sem_escrita(rota, escritas))
    pagina = contexto.new_page()
    pagina.on("dialog", lambda dialogo: dialogo.dismiss())
    pagina.on("pageerror", lambda erro: None if escritas else erros.append(str(erro).splitlines()[0]))
    pagina.goto(url, wait_until="load", timeout=ESPERA_MS * 5)
    escondidas = opcoes_no_computador - opcoes_ao_abrir(pagina)
    return faltas_no_celular({**pagina.evaluate(MEDIR_A_TELA, FOLGA_PX), "escondidas": escondidas}, erros)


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
            opcoes = opcoes_ao_abrir(pagina)
            do_celular = no_celular(navegador, url, opcoes)
            resultado = funcao(AlvoPlaywright(pagina))
            resultado["problemas"] = resultado["problemas"] + do_celular
        finally:
            navegador.close()
    resultado["escritas_barradas"] = escritas
    return resultado
