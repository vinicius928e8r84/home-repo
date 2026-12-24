import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

Fail = None
crew = None

ENDERECO = "127.0.0.1"
VOLTA_S = 5
TETO = 40_000
PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "decisoes")
ARQUIVOS = {"/": ("index.html", "text/html"), "/estilo.css": ("estilo.css", "text/css"), "/pagina.js": ("pagina.js", "text/javascript")}
CABECALHOS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
              "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}


class Porteiro(BaseHTTPRequestHandler):
    timeout = 20

    def log_message(self, *argumentos):
        return None

    def mandar(self, codigo, tipo, dados):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        for nome, valor in CABECALHOS.items():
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
        elif self.path in ARQUIVOS:
            nome, tipo = ARQUIVOS[self.path]
            with open(os.path.join(PASTA, nome), "rb") as f:
                self.mandar(200, tipo, f.read())
        else:
            self.recusar(404, "não existe")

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
        acao = {"/api/responder": decisoes.responder, "/api/desfazer": decisoes.desfazer}.get(self.path)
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
            print(json.dumps(dict(ok=False, step="decisoes", error="%s: %s" % (type(e).__name__, getattr(e, "error", e))), ensure_ascii=False), flush=True)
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
