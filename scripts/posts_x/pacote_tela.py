import argparse
import json
import re
import shutil
import tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from scripts.posts_x import dono, fila, mao, pacote, revisar, youtube

TELAS = Path(__file__).with_name("telas_pacote")
PORTA = 4492
RAIZ = "/pacote/"
DO_YOUTUBE = "/youtube/"
TELAS_DO_YOUTUBE = (Path(__file__).with_name("telas_youtube"), Path(__file__).with_name("telas"))
FEITOS = {"aprovar": "APROVOU", "desfazer": "DESFEZ o sim de", "anotar": "mandou notas para refazer", "recusar": "RECUSOU", "trazer": "trouxe de volta"}
TIPOS = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".mp4": "video/mp4",
}
NOME = re.compile(r"[a-z0-9_-]+\.[a-z0-9]+")
TRECHO = re.compile(r"bytes=(\d*)-(\d*)")


def trecho(pedido, tamanho):
    achado = TRECHO.fullmatch(pedido or "")
    if not achado or achado.groups() == ("", ""):
        return None
    inicio, fim = achado.groups()
    if not inicio:
        return max(0, tamanho - int(fim)), tamanho - 1
    return int(inicio), min(int(fim or tamanho - 1), tamanho - 1)


def resumo(pasta, ids):
    posts = [post for post in fila.ler(pasta)["posts"] if post["id"] in ids]
    return ", ".join(f"{pacote.NOMES[fila.rede_de(post)]} {post['id']}" for post in posts)


class Pedido(mao.Pedido):
    timeout = 30

    def _midia(self, caminho, achar=pacote.arquivo):
        numero, _, nome = caminho.partition("/")
        arquivo = achar(self.server.pasta, unquote(numero), nome)
        if not arquivo or not arquivo.is_file():
            return self._json(404, {"erro": "não existe"})
        tamanho = arquivo.stat().st_size
        parte = trecho(self.headers.get("Range"), tamanho)
        inicio, fim = parte or (0, tamanho - 1)
        if inicio > fim:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{tamanho}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        self.send_response(206 if parte else 200)
        if parte:
            self.send_header("Content-Range", f"bytes {inicio}-{fim}/{tamanho}")
        for cabecalho, valor in (("Content-Type", TIPOS.get(arquivo.suffix.lower(), "application/octet-stream")), ("Accept-Ranges", "bytes")):
            self.send_header(cabecalho, valor)
        self.send_header("Content-Length", str(fim - inicio + 1))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        return self._mandar(arquivo, inicio, fim + 1)

    def _mandar(self, arquivo, inicio, fim):
        with open(arquivo, "rb") as aberto:
            aberto.seek(inicio)
            while inicio < fim:
                pedaco = aberto.read(min(1 << 20, fim - inicio))
                if not pedaco:
                    return
                self.wfile.write(pedaco)
                inicio += len(pedaco)

    def _estatico(self, nome, pastas=(TELAS,)):
        arquivo = next((pasta / nome for pasta in pastas if (pasta / nome).is_file()), pastas[0] / nome)
        if not NOME.fullmatch(nome) or arquivo.suffix not in TIPOS or not arquivo.is_file():
            return self._json(404, {"erro": "não existe"})
        corpo = arquivo.read_bytes()
        if arquivo.suffix == ".html":
            corpo = revisar.com_barra(self.server.pasta, corpo)
        return self._responder(200, TIPOS[arquivo.suffix], corpo)

    def do_GET(self):
        caminho = urlsplit(self.path).path
        if caminho in ("/", "/pacote"):
            return mao.levar(self, RAIZ)
        if caminho == DO_YOUTUBE.rstrip("/"):
            return mao.levar(self, DO_YOUTUBE)
        if caminho.startswith(DO_YOUTUBE):
            return self._do_youtube(caminho.removeprefix(DO_YOUTUBE))
        if not caminho.startswith(RAIZ):
            return self._json(404, {"erro": "não existe"})
        nome = caminho.removeprefix(RAIZ)
        if nome == "dados.json":
            return self._json(200, pacote.montar(self.server.pasta) | {"copia": not self.server.real})
        if nome.startswith("midia/"):
            return self._midia(nome.removeprefix("midia/"))
        return self._estatico(nome or "index.html")

    def _do_youtube(self, nome):
        if nome == "dados.json":
            return self._json(200, youtube.montar(self.server.pasta) | {"copia": not self.server.real})
        if nome.startswith("midia/"):
            return self._midia(nome.removeprefix("midia/"), youtube.arquivo)
        return self._estatico(nome or "index.html", TELAS_DO_YOUTUBE)

    def do_POST(self):
        do_youtube = self.path.startswith(DO_YOUTUBE)
        acao = self.path.removeprefix(DO_YOUTUBE if do_youtube else RAIZ)
        if acao not in ("aprovar", "desfazer", *(youtube.ACOES if do_youtube else ())) or self.headers.get(mao.CABECALHO) != "1":
            return self._json(403, {"erro": "pedido recusado"})
        if self.server.real and not dono.e_o_dono(self):
            return self._json(403, {"erro": "só o dono, num aparelho dele"})
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            if not 0 < tamanho <= revisar.MAIOR_PEDIDO:
                raise ValueError
            itens = json.loads(self.rfile.read(tamanho))["itens"]
            mexidos, ficaram = self._agir(acao, itens)
        except revisar.Recusa as recusa:
            return self._recusar(409, str(recusa), f"pacote: {acao}", {})
        except (ValueError, KeyError, TypeError):
            return self._recusar(400, "pedido ilegível", f"pacote: {acao}", {})
        self._json(200, {"mexidos": mexidos, "ficaram": ficaram})
        if mexidos:
            nomes, aparelho = resumo(self.server.pasta, mexidos), self.headers.get("User-Agent", "")
            resto = f"; não deu para desfazer: {', '.join(ficaram)}" if ficaram else ""
            revisar.registrar(self.server.pasta, acao=f"pacote: {acao}", post=" ".join(mexidos), ok=True, aparelho=aparelho)
            resto += youtube.recado(self.server.pasta, mexidos, acao)
            self.server.avisar(f"posts: o dono {FEITOS[acao]} {nomes}{resto}")
        return None

    def _agir(self, acao, itens):
        if acao in youtube.ACOES:
            return youtube.agir(self.server.pasta, acao, itens), []
        if acao == "aprovar":
            return pacote.aprovar(self.server.pasta, itens), []
        return pacote.desfazer(self.server.pasta, itens)


def servidor(pasta, porta=PORTA):
    novo = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    novo.pasta, novo.real = pasta, pasta.resolve() == fila.PASTA.resolve()
    novo.avisar = mao.avisar if novo.real else lambda *_: False
    return novo


def main():
    argumentos = argparse.ArgumentParser(prog="python -m scripts.posts_x.pacote_tela")
    argumentos.add_argument("--porta", type=int, default=PORTA)
    argumentos.add_argument("--exemplo", action="store_true", help="itens inventados numa pasta temporária, nada real")
    opcoes = argumentos.parse_args()
    if not opcoes.exemplo:
        return servidor(fila.PASTA, opcoes.porta).serve_forever()
    from scripts.posts_x import pacote_exemplo
    pacote.item.pacotes.problemas = lambda _: []
    raiz = Path(tempfile.mkdtemp(prefix="pacote-exemplo-"))
    try:
        return servidor(pacote_exemplo.montar(raiz), opcoes.porta).serve_forever()
    finally:
        shutil.rmtree(raiz)


if __name__ == "__main__":
    main()
