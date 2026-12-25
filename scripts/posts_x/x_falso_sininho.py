import json
from urllib.parse import urlsplit

from scripts.posts_x import conta
from scripts.posts_x.x_falso_site import SiteFalso, _Atendente

PAGINA = """<!doctype html><meta charset="utf-8"><title>X de mentira</title>
<nav><a href="/home">Home</a><button data-testid="SideNav_AccountSwitcher_Button">Eu<br>@__CONTA__</button></nav>
<div data-testid="primaryColumn"></div>
<script>
const falha = "__FALHA__", coluna = document.querySelector('[data-testid="primaryColumn"]')
for (const tipo of ['click', 'mousedown', 'mousemove', 'keydown', 'wheel', 'touchstart', 'focusin'])
  addEventListener(tipo, () => fetch('/mexeu/' + tipo), true)
function no(pai, nome, atributos, texto) {
  const novo = document.createElement(nome)
  for (const [chave, valor] of Object.entries(atributos)) novo.setAttribute(chave, valor)
  novo.append(texto || '')
  pai.append(novo)
  return novo
}
function mostrar(aviso) {
  const linha = no(coluna, 'article', {'data-testid': aviso.tipo, tabindex: 0})
  linha.addEventListener('click', () => { location.href = aviso.links[0] })
  no(linha, 'a', {href: '/' + aviso.conta}, aviso.conta)
  no(linha, 'span', {}, aviso.titulo)
  for (const link of aviso.links) no(no(linha, 'a', {href: link}), 'time', {datetime: aviso.quando}, 'agora')
  no(linha, 'div', {'data-testid': 'tweetText'}, aviso.texto)
  no(linha, 'button', {'data-testid': 'reply'}, aviso.respostas)
  no(linha, 'button', {'data-testid': 'like'}, 'Like')
}
async function abrir() {
  navigator.serviceWorker?.register('/sw.js').catch(() => {})
  new WebSocket('ws://' + location.host + '/ws')
  navigator.sendBeacon('/telemetria', 'aberta')
  addEventListener('pagehide', () => navigator.sendBeacon('/telemetria', 'fechada'))
  for (const method of ['POST', 'PUT', 'PATCH', 'DELETE']) fetch('/i/api/marcar-como-lido', {method, body: '1', keepalive: true}).catch(() => {})
  no(document.body, 'iframe', {src: '/moldura'})
  if (window.SharedWorker) new SharedWorker('/compartilhado.js')
  if (window.fetchLater) fetchLater('/i/api/depois', {method: 'POST', body: '1', activateAfter: 0})
  const vazia = no(document.body, 'iframe', {}).contentWindow
  if (vazia.SharedWorker) new vazia.SharedWorker('/compartilhado.js')
  if (vazia.fetchLater) vazia.fetchLater('/i/api/depois-da-moldura', {method: 'POST', body: '1', activateAfter: 0})
  if (falha === 'sumiu') return
  if (falha === 'desvio') location.href = '/account/access'
  if (falha === 'recarrega') location.reload()
  const lista = await (await fetch('/i/api/avisos?robo=' + navigator.webdriver)).json()
  if (!lista.length) no(coluna, 'div', {'data-testid': 'emptyState'}, 'Nada por aqui')
  lista.forEach(mostrar)
  if (falha === 'captcha') no(document.body, 'iframe', {src: '/captcha'})
  if (falha === 'aviso') no(document.body, 'div', {role: 'dialog'}, 'Sua conta foi limitada')
  if (falha === 'troca') history.pushState({}, '', '/account/access')
  if (falha === 'janela') window.open('/home')
  if (falha === 'faixa') no(document.body, 'div', {}, 'Verify your identity to continue')
}
abrir()
</script>"""
AJUDANTE = "fetch('/ajudante-acordou', {method: 'POST', body: '1'}); addEventListener('fetch', evento => evento.respondWith(fetch(evento.request)))"
COMPARTILHADO = "fetch('/i/api/compartilhado', {method: 'POST', body: '1'})"


def aviso(numero, quando, **mais):
    padrao = {"tipo": "notification", "conta": "amiga", "titulo": "New post notifications for Amiga", "texto": "um agente novo"}
    padrao |= {"quando": quando.isoformat().replace("+00:00", ".000Z"), "links": [f"/amiga/status/{numero}"], "respostas": ""}
    return padrao | mais


class _Sininho(_Atendente):
    def do_GET(self):
        caminho = urlsplit(self.path).path
        self.server.pedidos.append(("GET", self.path))
        self.server.navegador = self.headers["User-Agent"]
        if caminho == "/i/api/avisos":
            return self._responder("application/json", json.dumps(self.server.avisos))
        if caminho == "/sw.js":
            return self._responder("text/javascript", AJUDANTE)
        if caminho == "/compartilhado.js":
            return self._responder("text/javascript", COMPARTILHADO)
        if caminho != "/notifications":
            return self._responder("text/html", '<input name="text">')
        falha = self.server.falhas.pop(0) if self.server.falhas else ""
        if falha == "login":
            self.send_response(302)
            self.send_header("Location", "/i/flow/login")
            return self.end_headers()
        arroba = {"outra_conta": f"{conta.ARROBA}_2", "nome_parecido": f"@{conta.ARROBA} @outra"}.get(falha, conta.ARROBA)
        pagina = PAGINA.replace("__FALHA__", falha).replace("__CONTA__", arroba)
        return self._responder("text/html; charset=utf-8", pagina, 429 if falha == "recusa" else 200)

    def _escrita(self):
        self.server.pedidos.append((self.command, self.path))
        self._responder("text/plain", "")

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _escrita


class SininhoFalso(SiteFalso):
    def __init__(self):
        super().__init__(None)
        self.RequestHandlerClass = _Sininho
        self.avisos, self.pedidos, self.navegador = [], [], ""

    def caminhos(self):
        return [caminho for _, caminho in self.pedidos]
