import hashlib
import json
import subprocess
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from scripts.coletor import guarda
from scripts.posts_x import fila, saiu, texto

PAGINA = Path(__file__).with_name("mao.html")
ARQUIVO = "na-mao.json"
VERSOES = "na-mao-versoes.json"
PORTA = 4489
CREW = Path.home() / "home-repo/scripts/crew.py"
CABECALHO = "X-Na-Mao"
PROCURAR_LINK = 1800


def avisar(mensagem):
    comando = [sys.executable, str(CREW), "tell", "chief", mensagem]
    try:
        return subprocess.run(comando, capture_output=True, timeout=120, check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def carregar(pasta):
    post = json.loads((pasta / ARQUIVO).read_text(encoding="utf-8"))
    imagem = (pasta / post["imagem"]).read_bytes()
    versao = hashlib.sha256(post["texto"].encode() + imagem).hexdigest()[:12]
    return post | {"versao": versao}, imagem


def _versoes(pasta):
    arquivo = pasta / VERSOES
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def lembrar(pasta, post):
    with guarda.tranca(pasta):
        vistas = _versoes(pasta)
        vistas[post["versao"]] = {"texto": post["texto"], "peca": post.get("peca")}
        guarda.trocar(pasta / VERSOES, json.dumps(vistas, ensure_ascii=False))


def _selo(post):
    return texto.selo(post["texto"].strip())


def ja_anotado(pasta, post):
    return saiu.anotado(pasta, datetime.now().astimezone(), _selo(post))


def parecido(pasta, post):
    agora = datetime.now().astimezone()
    return saiu.repetido(pasta, agora, [texto.igual(post["texto"])], post.get("peca"))


def anotar(pasta, versao):
    with guarda.tranca(pasta):
        post = _versoes(pasta).get(str(versao))
        if not post:
            return False, "não conheço esta versão. Recarregue a página"
        if ja_anotado(pasta, post):
            return False, "já estava anotado"
        agora = datetime.now().astimezone().isoformat(timespec="seconds")
        saiu.anotar_na_mao(pasta, agora, texto.igual(post["texto"]), post.get("peca"), _selo(post))
    return True, post["texto"].split("\n")[0]


def completar_links(pasta):
    brutos = pasta.parent / "bruto/x.jsonl"
    if not brutos.exists() or not (pasta / saiu.ARQUIVO).exists():
        return 0
    achados = []
    for item in guarda.ler(brutos):
        if item["tipo"] in ("post", "fio"):
            achados.append((texto.igual(item["texto"]), item["id"].removeprefix("x:"), item["data"].replace("Z", "+00:00")))
    with guarda.tranca(pasta):
        return saiu.completar(pasta, achados)


class Pedido(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _responder(self, codigo, tipo, corpo):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, codigo, dados):
        self._responder(codigo, "application/json; charset=utf-8", json.dumps(dados, ensure_ascii=False).encode())

    def do_GET(self):
        caminho, _, busca = self.path.partition("?")
        if caminho == "/":
            return self._responder(200, "text/html; charset=utf-8", PAGINA.read_bytes())
        if caminho not in ("/post.json", "/imagem.png"):
            return self._json(404, {"erro": "não existe"})
        post, imagem = carregar(self.server.pasta)
        if caminho == "/imagem.png":
            if parse_qs(busca).get("v", [post["versao"]]) != [post["versao"]]:
                return self._json(409, {"erro": "o post foi trocado. Recarregue a página"})
            return self._responder(200, "image/png", imagem)
        lembrar(self.server.pasta, post)
        dados = {chave: post.get(chave) for chave in ("texto", "aviso", "versao")}
        dados |= {"postado": ja_anotado(self.server.pasta, post), "parecido": parecido(self.server.pasta, post)}
        return self._json(200, dados)

    def do_POST(self):
        if self.path != "/ja-postei" or self.headers.get(CABECALHO) != "1":
            return self._json(403, {"erro": "pedido recusado"})
        try:
            tamanho = min(int(self.headers.get("Content-Length", 0)), 1000)
            versao = json.loads(self.rfile.read(tamanho))["versao"]
        except (ValueError, KeyError, TypeError):
            return self._json(400, {"erro": "pedido ilegível"})
        feito, resposta = anotar(self.server.pasta, versao)
        if not feito:
            return self._json(409, {"erro": resposta})
        avisado = self.server.avisar(f"x-posts: o dono marcou JÁ POSTEI na página (post que começa com '{resposta}')")
        return self._json(200, {"avisado": avisado})


def servidor(pasta, porta, aviso):
    novo = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    novo.pasta, novo.avisar = pasta, aviso
    return novo


def _procurar_links(pasta, parar):
    while not parar.wait(PROCURAR_LINK):
        completar_links(pasta)


if __name__ == "__main__":
    completar_links(fila.PASTA)
    threading.Thread(target=_procurar_links, args=(fila.PASTA, threading.Event()), daemon=True).start()
    servidor(fila.PASTA, PORTA, avisar).serve_forever()
