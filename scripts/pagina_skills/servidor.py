import argparse
import ipaddress
import json
import logging
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .guarda import Guarda, preparar_pasta
from .ligacao import criar_lista
from .lista import ListaFalsa
from .recepcao import Limite, Recepcao, registro

USO = "Serve a página das skills e recebe o email."
AQUI = Path(__file__).parent
WEB = AQUI / "web"
TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".woff": "font/woff",
         ".jpg": "image/jpeg", ".js": "text/javascript; charset=utf-8"}
CORPO_MAXIMO = 4096
REENVIO_S = 60
BASE = "/skills"
ESTATICOS = {".css", ".woff", ".jpg", ".js"}
CACHE_ESTATICO = "public, max-age=300"
CABECALHOS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def visitante(conexao: str, repassado: str | None) -> str:
    quem = conexao
    if repassado and ipaddress.ip_address(conexao).is_loopback:
        quem = repassado.split(",")[-1].strip()
    try:
        endereco = ipaddress.ip_address(quem)
    except ValueError:
        return conexao
    if endereco.version == 6:
        return str(ipaddress.ip_network((endereco, 64), strict=False))
    return str(endereco)


def arquivos(catalogo: dict, foto: Path) -> dict[str, Path]:
    rotas = {f"{BASE}/{p.relative_to(WEB)}": p for p in WEB.rglob("*") if p.suffix in TIPOS}
    rotas |= {f"{BASE}/{nome}": WEB / f"{nome}.html" for nome in ("privacy", "confirmed")}
    rotas[f"{BASE}/foto/vinicius.jpg"] = foto.resolve(strict=True)
    return rotas | {f"/{nome}": WEB / "pagina.html" for nome in catalogo}


class Pedido(BaseHTTPRequestHandler):
    server: "Servidor"
    timeout = 15

    def do_GET(self):
        arquivo = self.server.arquivos.get(urlsplit(self.path).path.rstrip("/"))
        if arquivo is None:
            return self.responder(404, b"Not found", "text/plain")
        return self.responder(200, arquivo.read_bytes(), TIPOS[arquivo.suffix])

    def do_POST(self):
        dados = self.ler() if urlsplit(self.path).path == f"{BASE}/subscribe" else None
        if dados is None:
            return self.responder_json(400, {"error": "request"})
        quem = visitante(self.client_address[0], self.headers.get("X-Forwarded-For"))
        return self.responder_json(*self.server.recepcao.receber(dados, quem))

    def ler(self) -> dict | None:
        tamanho = self.headers.get("Content-Length", "")
        if self.headers.get_content_type() != "application/json" or not tamanho.isdecimal():
            return None
        if int(tamanho) > CORPO_MAXIMO:
            return None
        try:
            dados = json.loads(self.rfile.read(int(tamanho)))
        except ValueError:
            return None
        return dados if isinstance(dados, dict) else None

    def responder_json(self, codigo: int, corpo: dict):
        self.responder(codigo, json.dumps(corpo).encode(), "application/json")

    def responder(self, codigo: int, corpo: bytes, tipo: str):
        cabecalhos = {**CABECALHOS, "Content-Type": tipo, "Content-Length": len(corpo)}
        if tipo in {TIPOS[final] for final in ESTATICOS}:
            cabecalhos["Cache-Control"] = CACHE_ESTATICO
        if self.server.ensaio:
            cabecalhos["X-Robots-Tag"] = "noindex"
        self.send_response(codigo)
        for nome, valor in cabecalhos.items():
            self.send_header(nome, str(valor))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *_):
        return


def montar_recepcao(pasta: Path, *, falsa: bool) -> Recepcao:
    catalogo = json.loads((AQUI / "catalogo.json").read_text(encoding="utf-8"))
    pasta = preparar_pasta(pasta)
    lista = criar_lista(pasta, os.environ, falsa=falsa)
    return Recepcao(catalogo, Guarda(pasta, "falsa.db" if falsa else "kit.db"), lista, Limite())


class Servidor(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, porta: int, recepcao: Recepcao, foto: Path, reenvio_s: float = REENVIO_S):
        self.recepcao = recepcao
        self.arquivos = arquivos(recepcao.catalogo, foto)
        self.reenvio_s = reenvio_s
        self.ensaio = isinstance(recepcao.lista, ListaFalsa)
        self.envio = threading.Thread(target=self.enviar_sempre, daemon=True)
        super().__init__(("127.0.0.1", porta), Pedido)
        self.envio.start()

    def enviar_sempre(self):
        while not self.recepcao.parar.is_set():
            try:
                self.passada()
            except Exception as erro:
                registro.error("envio falhou: %s", type(erro).__name__)
                self.recepcao.parar.wait(self.reenvio_s)

    def passada(self):
        recepcao = self.recepcao
        recepcao.novidade.clear()
        if quantos := recepcao.reenviar():
            registro.info("%d entraram na lista", quantos)
        if recepcao.falhou:
            recepcao.parar.wait(self.reenvio_s)
        elif not recepcao.parar.is_set() and not recepcao.guarda.na_espera(1):
            recepcao.novidade.wait(self.reenvio_s)

    def server_close(self):
        if self.envio.is_alive():
            self.recepcao.parar.set()
            self.recepcao.novidade.set()
            self.envio.join()
        super().server_close()

    def handle_error(self, request, client_address):
        registro.error("pedido interrompido")


def main():
    opcoes = argparse.ArgumentParser(description=USO)
    opcoes.add_argument("--porta", type=int, required=True)
    opcoes.add_argument("--dados", type=Path, required=True)
    opcoes.add_argument("--reenvio", type=float, default=REENVIO_S)
    opcoes.add_argument("--lista-falsa", action="store_true")
    opcoes.add_argument("--foto", type=Path, required=True)
    escolhas = opcoes.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    recepcao = montar_recepcao(escolhas.dados, falsa=escolhas.lista_falsa)
    with Servidor(escolhas.porta, recepcao, escolhas.foto, escolhas.reenvio) as servidor:
        registro.info("http://127.0.0.1:%d", escolhas.porta)
        servidor.serve_forever()


if __name__ == "__main__":
    main()
