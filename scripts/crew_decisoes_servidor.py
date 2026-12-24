import json
import os
import re
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

Fail = None
crew = None

ENDERECO = "127.0.0.1"
VOLTA_S = 5
TETO = 40_000
AQUI = os.path.dirname(os.path.abspath(__file__))
LETRA = os.path.join(AQUI, "video", "fontes-tipo", "ShantellSans-Bold.ttf")
PASTA = os.path.join(AQUI, "decisoes")
ARQUIVOS = {"/": ("index.html", "text/html"), "/estilo.css": ("estilo.css", "text/css"), "/pagina.js": ("pagina.js", "text/javascript"), "/visual.js": ("visual.js", "text/javascript")}
CABECALHOS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
              "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}


GUARDAVEL = {"Cache-Control": "private, max-age=604800, immutable"}
MIDIA = re.compile(r"/midia/([0-9a-f]{24}(\.[a-z]+))")


def achar_arquivo(pedido):
    if pedido in ARQUIVOS:
        return os.path.join(PASTA, ARQUIVOS[pedido][0]), ARQUIVOS[pedido][1], False
    if pedido == "/letra.ttf":
        return LETRA, "font/ttf", True
    slide = crew.module("crew_slide")
    midia = MIDIA.fullmatch(pedido)
    if midia and midia.group(2) in slide.IMAGENS:
        return os.path.join(slide.pasta(), midia.group(1)), slide.IMAGENS[midia.group(2)], True
    return None, None, False


class Porteiro(BaseHTTPRequestHandler):
    timeout = 20

    def log_message(self, *argumentos):
        return None

    def mandar(self, codigo, tipo, dados, cabecalhos=None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo + "; charset=utf-8" * tipo.startswith(("text/", "application/")))
        self.send_header("Content-Length", str(len(dados)))
        for nome, valor in dict(CABECALHOS, **(cabecalhos or {})).items():
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(dados)

    def responder(self, codigo, corpo):
        self.mandar(codigo, "application/json", json.dumps(corpo, ensure_ascii=False).encode("utf-8"))

    def recusar(self, codigo, erro):
        self.close_connection = True
        self.responder(codigo, dict(ok=False, erro=erro))

    def casa_certa(self):
        return self.headers.get("Host", "") in {urllib.parse.urlsplit(o).netloc for o in self.server.origens}

    def do_GET(self):
        if not self.casa_certa():
            self.recusar(403, "endereço recusado")
        elif self.path == "/api/lista":
            self.responder(200, crew.module("crew_decisoes").lista())
        else:
            self.mandar_arquivo()

    def mandar_arquivo(self):
        caminho, tipo, guardar = achar_arquivo(self.path)
        try:
            with open(caminho, "rb") as f:
                dados = f.read()
        except (OSError, TypeError):
            self.recusar(404, "não existe")
            return
        self.mandar(200, tipo, dados, GUARDAVEL if guardar else None)

    def pedido(self):
        declarado = self.headers.get("Content-Length") or ""
        if not (declarado.isascii() and declarado.isdigit()) or int(declarado) > TETO:
            return None
        try:
            lido = json.loads(self.rfile.read(int(declarado)))
        except ValueError:
            return None
        return lido if isinstance(lido, dict) else None

    def do_POST(self):
        decisoes = crew.module("crew_decisoes")
        acao = {"/api/responder": decisoes.responder, "/api/desfazer": decisoes.desfazer, "/api/pular": decisoes.pular}.get(self.path)
        if not self.casa_certa() or self.headers.get("Origin") not in self.server.origens:
            self.recusar(403, "origem recusada")
            return
        if not acao or self.headers.get_content_type() != "application/json":
            self.recusar(404, "não existe")
            return
        pedido = self.pedido()
        if pedido is None:
            self.recusar(400, "pedido inválido")
            return
        try:
            self.responder(200, acao(pedido))
        except Fail as e:
            self.recusar(409, e.error)
        except OSError:
            self.recusar(500, "não consegui guardar em disco")


def girar():
    while True:
        try:
            crew.module("crew_decisoes").rodada()
        except Exception as e:
            sys.stderr.write(json.dumps(dict(ok=False, step="decisoes", error="%s: %s" % (type(e).__name__, getattr(e, "error", e))), ensure_ascii=False) + "\n")
        time.sleep(VOLTA_S)


def montar(porta, origens):
    if not origens:
        raise Fail("decisoes", "diga de onde a página abre: --origem https://<máquina>:<porta>")
    feito = ThreadingHTTPServer((ENDERECO, porta), Porteiro)
    feito.daemon_threads = True
    feito.origens = frozenset(o.rstrip("/") for o in origens)
    return feito


def servir(porta, origens):
    servidor = montar(porta, origens)
    crew.module("crew_decisoes")
    threading.Thread(target=girar, daemon=True).start()
    servidor.serve_forever()
