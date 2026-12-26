import argparse
import html
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, urlsplit

from .ajustes import guardar_ajustes, ler_ajustes
from .guarda import preparar_pasta
from .kit import API
from .kit_conta import ChaveRecusadaError, KitForaError, achar_formulario

PAGINA = Path(__file__).parent / "dono" / "chave.html"
CORPO_MAXIMO = 2048
TAMANHO_DA_CHAVE = range(10, 301)
POLITICA = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors "
CABECALHOS = {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store",
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}
SEM_CHAVE = "Nenhuma chave guardada ainda."
COM_CHAVE = "Já existe uma chave guardada. Se você colar outra, ela troca a antiga."
COMPLETA = "Chave guardada, e o formulário skills foi encontrado. Pode fechar esta página."
SEM_FORMULARIO = "Chave guardada. Falta achar no Kit um formulário, e só um, com o nome skills."
MAL_COLADA = "Isso não parece uma chave do Kit. Copie de novo e tente outra vez."
KIT_FORA = "O Kit não respondeu, então não guardei. Tente de novo em um minuto."


def guardar_chave(pasta: Path, chave: str, api: str) -> tuple[int, str]:
    if len(chave) not in TAMANHO_DA_CHAVE or not chave.isascii() or not chave.isprintable() or " " in chave:
        return 400, MAL_COLADA
    try:
        formulario = achar_formulario(chave, api)
    except ChaveRecusadaError as erro:
        return 400, str(erro)
    except KitForaError:
        return 502, KIT_FORA
    guardar_ajustes(pasta, {"KIT_API_KEY": chave, "KIT_FORM_ID": str(formulario or "")})
    return 200, COMPLETA if formulario else SEM_FORMULARIO


class Pedido(BaseHTTPRequestHandler):
    server: "ServidorDaChave"
    timeout = 15

    def do_GET(self):
        if not self.do_dono() or self.path != "/":
            return self.mostrar(404, "Página não encontrada.")
        return self.mostrar(200, COM_CHAVE if ler_ajustes(self.server.pasta).get("KIT_API_KEY") else SEM_CHAVE)

    def do_POST(self):
        tamanho = self.headers.get("Content-Length", "")
        da_pagina = urlsplit(self.headers.get("Origin", "")).netloc == self.headers.get("Host")
        if not self.do_dono() or not da_pagina or self.path != "/guardar":
            return self.mostrar(403, "Este aparelho não pode guardar a chave.")
        if not tamanho.isdecimal() or int(tamanho) > CORPO_MAXIMO:
            return self.mostrar(400, MAL_COLADA)
        campos = parse_qs(self.rfile.read(int(tamanho)).decode("ascii", "replace"))
        chave = campos.get("chave", [""])[0].strip()
        return self.mostrar(*guardar_chave(self.server.pasta, chave, self.server.api))

    def do_dono(self) -> bool:
        return self.headers.get("Tailscale-User-Login") == self.server.dono

    def mostrar(self, codigo: int, aviso: str):
        molde = Template(PAGINA.read_text(encoding="utf-8"))
        corpo = molde.substitute(aviso=html.escape(aviso)).encode()
        cabecalhos = {"Content-Security-Policy": POLITICA + self.server.moldura, "Content-Length": str(len(corpo))}
        self.send_response(codigo)
        for nome, valor in {**CABECALHOS, **cabecalhos}.items():
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *_):
        return


class ServidorDaChave(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, porta: int, pasta: Path, dono: str, api: str = API):
        self.pasta, self.dono, self.api = preparar_pasta(pasta), dono, api
        self.moldura = "'none'"
        super().__init__(("127.0.0.1", porta), Pedido)

    def handle_error(self, request, client_address):
        return


def main():
    opcoes = argparse.ArgumentParser(description="Página na tailnet onde o dono guarda a chave do Kit.")
    opcoes.add_argument("--porta", type=int, required=True)
    opcoes.add_argument("--dados", type=Path, required=True)
    opcoes.add_argument("--dono", required=True)
    opcoes.add_argument("--moldura", default="'none'", help="a página que mostra este campo por dentro")
    escolhas = opcoes.parse_args()
    api = os.environ.get("KIT_API_URL") or API
    with ServidorDaChave(escolhas.porta, escolhas.dados, escolhas.dono, api) as servidor:
        servidor.moldura = escolhas.moldura
        servidor.serve_forever()


if __name__ == "__main__":
    main()
