import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from scripts.posts_x import conta

PAGINA = """<!doctype html><meta charset="utf-8"><title>X de mentira</title>
<nav><button data-testid="SideNav_AccountSwitcher_Button">Eu @__CONTA__</button></nav>
__CORPO__
<div data-testid="tweetTextarea_0" contenteditable="true">campo da página de trás</div>
<div id="escrever" role="dialog" __ESCONDIDO__>
<div data-testid="tweetTextarea_0" contenteditable="true" role="textbox" style="min-height:40px;border:1px solid;white-space:pre-wrap"></div>
<div data-testid="tweetTextarea_0_label"></div>
<input type="file" data-testid="fileInput">
<div data-testid="attachments"></div>
<button data-testid="__BOTAO__">Post</button>
</div>
<script>
const falha = "__FALHA__", respostaA = {resposta_solta: "", resposta_a_outro: "999"}[falha] ?? "__RESPOSTA__"
const campo = document.querySelector('#escrever [data-testid="tweetTextarea_0"]')
let colado = false
if (falha === 'rascunho') campo.insertAdjacentHTML('afterend', '<div data-testid="tweetTextarea_1" contenteditable="true"><div>rascunho velho</div></div>')
campo.addEventListener('beforeinput', evento => { colado ||= (evento.data || '').includes('\\n') })
const botao = document.querySelector('#escrever button')
document.querySelector('[data-testid="reply"]')?.addEventListener('click', () => {
  const janela = document.querySelector('#escrever')
  if (respostaA) janela.insertAdjacentHTML('afterbegin', '<article><a href="/__CONTA__/status/' + respostaA + '">post</a></article>')
  if (falha === 'resposta_com_outro') janela.insertAdjacentHTML('afterbegin', '<article><a href="/__CONTA__/status/999">outro</a></article>')
  janela.hidden = false
})
const anexar = () => document.querySelector('[data-testid="attachments"]').append(document.createElement('img'))
if (falha === 'anexo_sobrando') anexar()
if (falha === 'captcha_tarde') campo.addEventListener('input', () => document.body.insertAdjacentHTML('beforeend', '<iframe src="/captcha"></iframe>'), {once: true})
if (falha === 'texto') campo.addEventListener('input', () => campo.append(' .'), {once: true})
const faixa = frase => document.body.insertAdjacentHTML('afterbegin', '<div>' + frase + '</div>')
if (falha === 'faixa') faixa('Confirme sua identidade para continuar')
if (falha === 'faixa_tarde') campo.addEventListener('input', () => faixa('Verify your identity to continue'), {once: true})
if (falha === 'escreve_sozinho') fetch('/enviar', {method: 'POST', body: JSON.stringify({texto: 'sozinho', anexos: [], respostaA: ''})})
if (falha === 'vigia') for (const tipo of ['click', 'keydown', 'beforeinput', 'focusin']) addEventListener(tipo, () => { new Image().src = '/mexeu' }, true)
document.querySelector('input[type=file]').addEventListener('change', () => {
  if (falha === 'imagem') { botao.disabled = true; return }
  anexar()
})
botao.addEventListener('click', async () => {
  botao.disabled = true
  const campos = [...document.querySelectorAll('#escrever [contenteditable]')]
  const texto = campos.flatMap(um => [...um.childNodes]).map(no => no.textContent).join(colado ? ' ' : '\\n')
  const anexos = await Promise.all([...document.querySelector('input[type=file]').files].map(arquivo => arquivo.text()))
  const resposta = await (await fetch('/enviar', {method: 'POST', body: JSON.stringify({texto, anexos, respostaA})})).json()
  if (falha === 'sem_confirmacao') return
  const aviso = document.createElement('div')
  aviso.dataset.testid = 'toast'
  aviso.innerHTML = '<a href="' + (falha.split('aviso:')[1] ?? '/__CONTA__/status/' + resposta.id) + '">ver</a>'
  document.body.append(aviso)
})
</script>"""
ARTIGO = """<article><a href="/__CONTA__/status/__RESPOSTA__">post</a><div data-testid="tweetText">verify your identity</div><button data-testid="reply">Reply</button></article>"""


class _Atendente(BaseHTTPRequestHandler):
    def _responder(self, tipo, corpo, codigo=200):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.end_headers()
        self.wfile.write(corpo.encode())

    def _fora_da_janela(self, caminho):
        if caminho == "/i/flow/login":
            return self._responder("text/html", '<input name="text">')
        if caminho == "/mexeu":
            self.server.mexidas.append(caminho)
            return self._responder("text/plain", "")
        if caminho == "/login":
            fica = self.server.falhas.pop(0) == "fica" if self.server.falhas else False
            volta = '<input name="text">' if fica else "<script>setTimeout(() => location.href = '/home', 300)</script>"
            return self._responder("text/html", volta)
        return self._responder("text/plain", "", 404)

    def do_GET(self):
        caminho = urlsplit(self.path).path
        if caminho not in ("/compose/post", "/home") and "/status/" not in caminho:
            return self._fora_da_janela(caminho)
        falha = self.server.falhas.pop(0) if self.server.falhas else ""
        if falha in ("login", "outro_endereco"):
            self.send_response(302)
            self.send_header("Location", "/i/flow/login" if falha == "login" else "/home")
            return self.end_headers()
        resposta_a = caminho.rsplit("/", 1)[1] if "/status/" in caminho else ""
        pagina = PAGINA.replace("__CORPO__", ARTIGO if resposta_a else "")
        if falha == "captcha":
            pagina += '<iframe src="/captcha"></iframe>'
        if falha == "desafio":
            pagina += '<iframe src="/challenges.cloudflare.com/turnstile"></iframe>'
        if falha == "senha":
            pagina += '<input name="password" type="password">'
        trocas = {"__CONTA__": f"{conta.ARROBA}_2" if falha == "outra_conta" else conta.ARROBA, "__FALHA__": falha, "__RESPOSTA__": resposta_a}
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
        self.x, self.falhas, self.enviados, self.mexidas = x, [], [], []
        self.base = f"http://127.0.0.1:{self.server_port}"
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()

    def fechar(self):
        self.shutdown()
        self.server_close()
