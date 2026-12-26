import importlib.util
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
NOMES = ("estilo.css", "recursos.css", "visual.js", "envio.js", "lente.js", "comparar.js", "editor.js", "fim.js", "notas.js", "recibo.js", "pagina.js")
ARQUIVOS = {"/": ("index.html", "text/html"), **{"/" + n: (n, "text/css" if n.endswith(".css") else "text/javascript") for n in NOMES}}
CABECALHOS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
              "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data: blob:; media-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}


GUARDAVEL = {"Cache-Control": "private, max-age=604800, immutable"}
MIDIA = re.compile(r"/midia/([0-9a-f]{24}(\.[a-z0-9]+))")


FATIA = re.compile(r"bytes=(\d{0,12})-(\d{0,12})")
FATIA_MAX = 4_000_000


def fatia(pedida, tamanho):
    achada = FATIA.fullmatch(pedida or "")
    if not achada or not any(achada.groups()):
        return None
    de, ate = achada.groups()
    inicio = int(de) if de else max(0, tamanho - int(ate))
    fim = min(tamanho, int(ate) + 1) if de and ate else tamanho
    return inicio, min(fim, inicio + FATIA_MAX)


def carregar_conversa(caminho):
    if not caminho:
        return None
    ficha = importlib.util.spec_from_file_location("conversa_do_dono", caminho)
    if not ficha or not os.path.isfile(caminho):
        raise Fail("decisoes", "não achei a conversa em %s" % caminho)
    modulo = importlib.util.module_from_spec(ficha)
    ficha.loader.exec_module(modulo)
    return modulo


def achar_arquivo(pedido):
    if pedido in ARQUIVOS:
        return os.path.join(PASTA, ARQUIVOS[pedido][0]), ARQUIVOS[pedido][1], False
    if pedido == "/letra.ttf":
        return LETRA, "font/ttf", True
    slide = crew.module("crew_slide")
    midia = MIDIA.fullmatch(pedido)
    if midia and midia.group(2) in slide.MIDIAS:
        return os.path.join(slide.pasta(), midia.group(1)), slide.MIDIAS[midia.group(2)], True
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

    def conversa_atendeu(self):
        return bool(self.server.conversa) and self.server.conversa.atender(self, self.server.origens)

    def e_o_dono(self):
        if not self.server.conversa:
            return True
        try:
            self.server.conversa.dono(self)
        except self.server.conversa.Recusa as e:
            self.recusar(getattr(e, "codigo", 403), str(e))
            return False
        return True

    def do_GET(self):
        if self.conversa_atendeu():
            return
        if not self.casa_certa():
            self.recusar(403, "endereço recusado")
        elif self.path == "/api/lista":
            self.responder(200, dict(crew.module("crew_decisoes").lista(), volta=self.server.volta))
        else:
            self.mandar_arquivo()

    def mandar_arquivo(self):
        caminho, tipo, guardar = achar_arquivo(self.path)
        try:
            with open(caminho, "rb") as f:
                tamanho = os.fstat(f.fileno()).st_size
                parte = fatia(self.headers.get("Range"), tamanho) if guardar else None
                f.seek(parte[0] if parte else 0)
                dados = f.read(max(0, parte[1] - parte[0]) if parte else -1)
        except (OSError, TypeError):
            self.recusar(404, "não existe")
            return
        if parte and not dados:
            self.mandar(416, tipo, b"", {"Content-Range": "bytes */%d" % tamanho})
        elif parte:
            self.mandar(206, tipo, dados, dict(GUARDAVEL, **{"Content-Range": "bytes %d-%d/%d" % (parte[0], parte[0] + len(dados) - 1, tamanho)}))
        else:
            self.mandar(200, tipo, dados, dict(GUARDAVEL, **{"Accept-Ranges": "bytes"}) if guardar else None)

    def pedido(self):
        declarado = self.headers.get("Content-Length") or ""
        if not (declarado.isascii() and declarado.isdigit()) or int(declarado) > TETO:
            return None
        try:
            cru = json.loads(self.rfile.read(int(declarado)))
            lido = json.loads(json.dumps(cru, ensure_ascii=False).encode("utf-8", "replace"))
        except ValueError:
            return None
        return lido if isinstance(lido, dict) else None

    def acao(self):
        decisoes, notas = crew.module("crew_decisoes"), crew.module("crew_notas")
        return {"/api/responder": decisoes.responder, "/api/desfazer": decisoes.desfazer, "/api/pular": decisoes.pular,
                "/api/anotar": notas.anotar, "/api/apagar-nota": notas.apagar}.get(self.path)

    def do_POST(self):
        if self.conversa_atendeu():
            return
        acao = self.acao()
        if not self.casa_certa() or self.headers.get("Origin") not in self.server.origens:
            self.recusar(403, "origem recusada")
            return
        if not acao or self.headers.get_content_type() != "application/json":
            self.recusar(404, "não existe")
            return
        if not self.e_o_dono():
            return
        pedido = self.pedido()
        if pedido is None:
            self.recusar(400, "pedido inválido")
            return
        self.executar(acao, pedido)

    def so_com_conversa(self, pedido):
        if self.path == "/api/responder" and not self.server.conversa and crew.module("crew_decisoes").pede_o_dono(pedido.get("id")):
            raise Fail("responder", "esta página não confere quem envia; gasto e aprovação só valem com --conversa")

    def executar(self, acao, pedido):
        try:
            self.so_com_conversa(pedido)
            pedido["imagens"] = crew.module("crew_imagens").do_pedido(self.server.conversa, pedido)
            self.responder(200, acao(pedido))
        except Fail as e:
            self.recusar(409, e.error)
        except OSError:
            self.recusar(500, "não consegui guardar em disco")
        except Exception as e:
            sys.stderr.write("%s: %s\n" % (type(e).__name__, e))
            self.recusar(500, "o servidor quebrou neste envio")


def girar():
    while True:
        try:
            crew.module("crew_decisoes").rodada()
        except Exception as e:
            sys.stderr.write(json.dumps(dict(ok=False, step="decisoes", error="%s: %s" % (type(e).__name__, getattr(e, "error", e))), ensure_ascii=False) + "\n")
        time.sleep(VOLTA_S)


def montar(porta, origens, conversa=None, volta=None):
    if not origens:
        raise Fail("decisoes", "diga de onde a página abre: --origem https://<máquina>:<porta>")
    feito = ThreadingHTTPServer((ENDERECO, porta), Porteiro)
    if volta and not volta.startswith("https://"):
        raise Fail("decisoes", "--volta é um endereço https://")
    feito.conversa = carregar_conversa(conversa)
    feito.volta = volta or ""
    feito.resumo_da_rodada = lambda desde: crew.module("crew_decisoes").resumo_da_rodada(desde)
    feito.daemon_threads = True
    feito.origens = frozenset(o.rstrip("/") for o in origens)
    return feito


def servir(porta, origens, conversa=None, volta=None):
    servidor = montar(porta, origens, conversa, volta)
    crew.module("crew_decisoes")
    threading.Thread(target=girar, daemon=True).start()
    servidor.serve_forever()
