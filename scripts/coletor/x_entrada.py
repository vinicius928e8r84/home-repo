import argparse
import html
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from scripts.coletor import x_conta

TETO_DO_FORMULARIO = 4096
MOLDE = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Conectar o X</title>
<style>:root{{color-scheme:light dark}}body{{font:17px/1.5 system-ui;max-width:34rem;margin:0 auto;padding:24px}}
input,button{{font:inherit;width:100%;box-sizing:border-box;padding:12px;margin:4px 0 16px}}</style>{corpo}</html>"""
FORMULARIO = """<h1>Conectar o X</h1><p>Cole os dois códigos da tela “Keys and tokens”. Eles ficam só na VPS.</p>
<form method="post" action="/entrar"><label>Client ID<input name="client_id" required autocomplete="off"></label>
<label>Client Secret<input name="client_secret" type="password" required autocomplete="off"></label>
<button>Continuar no X</button></form>"""


class Entrada:
    def __init__(self, volta, concluir=x_conta.concluir_login):
        self.volta = volta
        self.concluir = concluir
        self.pendente = None
        self.pronto = False

    def comecar(self, client_id, client_secret):
        codigos = {"client_id": client_id, "client_secret": client_secret}
        endereco, self.pendente = x_conta.pedido_de_login(codigos, self.volta)
        return endereco

    def voltar(self, codigo, estado):
        pedido = self.pendente
        if not pedido or not codigo or not secrets.compare_digest(estado.encode(), pedido["estado"].encode()):
            return 400, "<h1>Não deu certo</h1><p>O X não confirmou. <a href='/'>Tentar de novo</a></p>"
        self.pendente = None
        try:
            nome = self.concluir(pedido, codigo)
        except (OSError, KeyError, ValueError, RuntimeError):
            return 502, "<h1>Não deu certo</h1><p>O X recusou. Confira os dois códigos e se o crédito já foi comprado. <a href='/'>Tentar de novo</a></p>"
        self.pronto = True
        return 200, f"<h1>Pronto</h1><p>Conectado como @{html.escape(nome)}. Pode fechar esta página.</p>"


class Atendente(BaseHTTPRequestHandler):
    def _responder(self, codigo, corpo="", **cabecalhos):
        self.send_response(codigo)
        for nome, valor in {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", **cabecalhos}.items():
            self.send_header(nome, valor)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(MOLDE.format(corpo=corpo).encode())

    def do_GET(self):
        entrada = self.server.entrada
        partes = urlsplit(self.path)
        if partes.path == "/":
            return self._responder(200, FORMULARIO)
        if partes.path != urlsplit(entrada.volta).path:
            return self._responder(404, "<h1>Página não encontrada</h1>")
        campos = parse_qs(partes.query)
        self._responder(*entrada.voltar(campos.get("code", [""])[0], campos.get("state", [""])[0]))
        if entrada.pronto:
            threading.Thread(target=self.server.shutdown).start()

    def do_POST(self):
        tamanho = int(self.headers.get("Content-Length", 0))
        campos = parse_qs(self.rfile.read(min(tamanho, TETO_DO_FORMULARIO)).decode())
        codigos = [campos.get(nome, [""])[0].strip() for nome in ("client_id", "client_secret")]
        if self.path != "/entrar" or not all(codigos):
            return self._responder(400, "<h1>Faltou um código</h1><p><a href='/'>Voltar</a></p>")
        self._responder(303, Location=self.server.entrada.comecar(*codigos))

    def log_message(self, *_):
        pass


def servidor(entrada, porta):
    novo = HTTPServer(("127.0.0.1", porta), Atendente)
    novo.entrada = entrada
    return novo


def main(argumentos=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor.x_entrada")
    analisador.add_argument("--volta", required=True, help="endereço https cadastrado no X, com o caminho")
    analisador.add_argument("--porta", type=int, default=4396)
    opcoes = analisador.parse_args(argumentos)
    with servidor(Entrada(opcoes.volta), opcoes.porta) as pagina:
        pagina.serve_forever()
    print("X conectado")


if __name__ == "__main__":
    sys.exit(main())
