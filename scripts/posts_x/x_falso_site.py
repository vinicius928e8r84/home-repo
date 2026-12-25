import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from scripts.posts_x import conta

PAGINA = """<!doctype html><meta charset="utf-8"><title>X de mentira</title>
<nav><button data-testid="SideNav_AccountSwitcher_Button">Eu @__CONTA__</button></nav>
__CORPO__
<div id="escrever" __ESCONDIDO__>
<div data-testid="tweetTextarea_0" contenteditable="true" role="textbox" style="min-height:40px;border:1px solid"></div>
<input type="file" data-testid="fileInput">
<div data-testid="attachments"></div>
<button data-testid="__BOTAO__">Post</button>
</div>
<script>
const falha = "__FALHA__", respostaA = "__RESPOSTA__"
const campo = document.querySelector('[data-testid="tweetTextarea_0"]')
const botao = document.querySelector('#escrever button')
document.querySelector('[data-testid="reply"]')?.addEventListener('click', () => document.querySelector('#escrever').hidden = false)
if (falha === 'texto') campo.addEventListener('input', () => campo.append(' .'), {once: true})
document.querySelector('input[type=file]').addEventListener('change', () => {
  if (falha === 'imagem') { botao.disabled = true; return }
  document.querySelector('[data-testid="attachments"]').append(document.createElement('img'))
})
botao.addEventListener('click', async () => {
  botao.disabled = true
  const texto = [...campo.childNodes].map(no => no.textContent).join('\\n')
  const anexos = document.querySelectorAll('[data-testid="attachments"] img').length
  const resposta = await (await fetch('/enviar', {method: 'POST', body: JSON.stringify({texto, anexos, respostaA})})).json()
  if (falha === 'sem_confirmacao') return
  const aviso = document.createElement('div')
  aviso.dataset.testid = 'toast'
  aviso.innerHTML = '<a href="/__CONTA__/status/' + resposta.id + '">ver</a>'
  document.body.append(aviso)
})
</script>"""
ARTIGO = """<article><a href="/__CONTA__/status/__RESPOSTA__">post</a><button data-testid="reply">Reply</button></article>"""


class _Atendente(BaseHTTPRequestHandler):
    def _responder(self, tipo, corpo, codigo=200):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.end_headers()
        self.wfile.write(corpo.encode())

    def do_GET(self):
        caminho, falha = urlsplit(self.path).path, self.server.falha or ""
        if falha == "login" and caminho != "/i/flow/login":
            self.send_response(302)
            self.send_header("Location", "/i/flow/login")
            return self.end_headers()
        if falha == "login":
            return self._responder("text/html", '<input name="text">')
        self.server.aberturas.append(caminho)
        resposta_a = caminho.rsplit("/", 1)[1] if "/status/" in caminho else ""
        pagina = PAGINA.replace("__CORPO__", ARTIGO if resposta_a else "")
        if falha == "captcha":
            pagina += '<iframe src="/captcha"></iframe>'
        trocas = {"__CONTA__": "outra_pessoa" if falha == "outra_conta" else conta.ARROBA, "__FALHA__": falha, "__RESPOSTA__": resposta_a}
        trocas |= {"__BOTAO__": "botaoNovo" if falha == "botao" else "tweetButton", "__ESCONDIDO__": "hidden" if resposta_a else ""}
        for marca, valor in trocas.items():
            pagina = pagina.replace(marca, valor)
        self._responder("text/html; charset=utf-8", pagina)

    def do_POST(self):
        dados = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.enviados.append(dados)
        corpo = {"text": dados["texto"]}
        if dados["anexos"]:
            corpo["media"] = {}
        if dados["respostaA"]:
            corpo["reply"] = {"in_reply_to_tweet_id": dados["respostaA"]}
        self._responder("application/json", json.dumps({"id": self.server.x.publicar(corpo)}))

    def log_message(self, *_):
        pass


class SiteFalso(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, x):
        super().__init__(("127.0.0.1", 0), _Atendente)
        self.x, self.falha, self.enviados, self.aberturas = x, None, [], []
        self.base = f"http://127.0.0.1:{self.server_port}"
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()

    def fechar(self):
        self.shutdown()
        self.server_close()
