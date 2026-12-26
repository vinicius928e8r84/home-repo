import hashlib
import json
import re
import subprocess
import sys
import threading
from datetime import datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from scripts.coletor import guarda
from scripts.posts_x import fila, marcar, midia, revisar, saiu, texto
from scripts.posts_x.trecho import entregar

PAGINA = Path(__file__).with_name("mao.html")
ARQUIVO = "na-mao.json"
VERSOES = "na-mao-versoes.json"
PORTA = 4489
CREW = Path.home() / "home-repo/scripts/crew.py"
CABECALHO = "X-Na-Mao"
PROCURAR_LINK = 1800
NA_REDE = re.compile(r"([a-z0-9-]+(?:\.[a-z0-9-]+)*\.ts\.net):849[01]")


def em_teste():
    return any(nome.startswith("scripts.posts_x.test_") for nome in sys.modules)


def avisar(mensagem, para="chief"):
    if em_teste():
        return False
    comando = [sys.executable, str(CREW), "tell", para, mensagem]
    try:
        return subprocess.run(comando, capture_output=True, timeout=120, check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def endereco_do_app(host):
    nome = NA_REDE.fullmatch(host or "")
    return f"https://{nome[1]}:8491/app/" if nome else ""


def levar(pedido, endereco):
    pedido.send_response(303)
    pedido.send_header("Location", endereco)
    pedido.send_header("Content-Length", "0")
    pedido.end_headers()


def _sem_checagem(pasta, numero):
    achado = next((p for p in revisar.ler(pasta)["posts"] if p["id"] == numero), None)
    return revisar.aviso_texto(achado["versoes"][-1] if achado else {})


def _bytes(pasta, nome):
    return (pasta / nome).read_bytes() if nome else b""


def _aprovado(pasta, numero):
    post = next((p for p in revisar.ler(pasta)["posts"] if p["id"] == numero), None)
    if not post or post["estado"] not in ("aprovado", "postado"):
        return {"texto": "", "imagem": "", "segurado": True, "revisao": numero}
    versao = post["versoes"][-1]
    novo = revisar._para_postar(versao) | {"peca": post.get("peca"), "revisao": numero}
    if versao.get("resposta"):
        novo["resposta"] = revisar._para_postar(versao["resposta"])
    return novo


def carregar(pasta, numero=None):
    post = _aprovado(pasta, numero) if numero else json.loads((pasta / ARQUIVO).read_text(encoding="utf-8"))
    imagem = _bytes(pasta, post["imagem"])
    resposta = post.get("resposta") or {}
    segundo = resposta.get("texto", "").encode() + _bytes(pasta, resposta.get("imagem"))
    versao = hashlib.sha256(post["texto"].encode() + imagem + segundo).hexdigest()[:12]
    return post | {"versao": versao}, imagem


def _versoes(pasta):
    arquivo = pasta / VERSOES
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def lembrar(pasta, post):
    with guarda.tranca(pasta):
        vistas = _versoes(pasta)
        vistas[post["versao"]] = {chave: post.get(chave) for chave in ("texto", "peca", "resposta")}
        guarda.trocar(pasta / VERSOES, json.dumps(vistas, ensure_ascii=False))


def ja_anotado(pasta, post):
    return saiu.anotado(pasta, datetime.now().astimezone(), post["texto"])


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
        for parte in (post, post.get("resposta")):
            if parte:
                saiu.anotar_na_mao(pasta, agora, parte["texto"], post.get("peca"))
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


def porque_nao_abrir(pasta, numero, versao):
    post = carregar(pasta, numero)[0]
    if post.get("segurado"):
        return "este post voltou para a revisão. Recarregue a página"
    if post["versao"] != versao:
        return "o post mudou. Recarregue a página"
    if any(midia.eh_video(parte.get("imagem")) for parte in (post, post.get("resposta") or {})):
        return "este post tem vídeo: poste pelo app novo, que guarda o vídeo para você anexar"
    return "você já postou este" if ja_anotado(pasta, post) else ""


class Pedido(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _responder(self, codigo, tipo, corpo):
        self.send_response(codigo)
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, codigo, dados):
        self._responder(codigo, "application/json; charset=utf-8", json.dumps(dados, ensure_ascii=False).encode())

    def _pagina(self, arquivo):
        corpo = revisar.com_barra(self.server.pasta, arquivo.read_bytes())
        return self._responder(200, "text/html; charset=utf-8", corpo)

    def _revisar(self, caminho):
        if caminho == "/revisar":
            self.send_response(301)
            self.send_header("Location", "revisar/")
            self.end_headers()
            return None
        if caminho == "/revisar/":
            return self._pagina(revisar.PAGINA)
        if caminho == "/revisar/revisar.js":
            return self._responder(200, "text/javascript; charset=utf-8", revisar.PAGINA.with_suffix(".js").read_bytes())
        if caminho == "/revisar/dados.json":
            return self._json(200, revisar.mostrar(self.server.pasta))
        nome = caminho.removeprefix("/revisar/img/")
        imagem = self.server.pasta / "revisar/img" / nome
        if not revisar.NOME.fullmatch(nome) or not imagem.exists():
            return self._json(404, {"erro": "não existe"})
        return entregar(self, imagem, "video/mp4" if midia.eh_video(nome) else "image/png")

    def _agir(self):
        acao, pedido = self.path.removeprefix("/revisar/"), {}
        aparelho = self.headers.get("User-Agent", "")
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            if not 0 < tamanho <= revisar.MAIOR_PEDIDO:
                raise revisar.Recusa("pedido grande demais")
            pedido = json.loads(self.rfile.read(tamanho))
            if not isinstance(pedido, dict):
                raise revisar.Recusa("pedido ilegível")
            if acao == "erro":
                revisar.registrar(self.server.pasta, acao=acao, motivo=pedido.get("motivo"), aparelho=aparelho)
                return self._json(200, {})
            resposta, aviso = revisar.agir(self.server.pasta, acao, pedido)
        except revisar.Recusa as recusa:
            return self._recusar(409, str(recusa), acao, pedido)
        except ValueError:
            return self._recusar(400, "pedido ilegível", acao, {})
        revisar.registrar(self.server.pasta, acao=acao, post=pedido.get("id"), ok=True, aparelho=aparelho)
        self._json(200, resposta)
        if aviso:
            self.server.avisar(aviso)
        return None

    def _recusar(self, codigo, motivo, acao, pedido):
        aparelho = self.headers.get("User-Agent", "")
        revisar.registrar(self.server.pasta, acao=acao, post=pedido.get("id"), motivo=motivo, aparelho=aparelho)
        return self._json(codigo, {"erro": motivo})

    def _segunda(self, post):
        return _bytes(self.server.pasta, (post.get("resposta") or {}).get("imagem"))

    def _imagem(self, conteudo):
        if not conteudo:
            return self._json(404, {"erro": "sem imagem"})
        return self._responder(200, "image/png", conteudo)

    def _post(self, caminho, numero):
        post, imagem = carregar(self.server.pasta, numero)
        if post.get("segurado"):
            segurado = {"segurado": True} | ({"revisao": numero} if numero else {})
            return self._json(200, segurado) if caminho == "/post.json" else self._json(404, {})
        if caminho != "/post.json":
            pedida = parse_qs(urlsplit(self.path).query).get("v", [post["versao"]])
            if pedida != [post["versao"]]:
                return self._json(409, {"erro": "o post foi trocado. Recarregue a página"})
            return self._imagem(imagem if caminho == "/imagem.png" else self._segunda(post))
        lembrar(self.server.pasta, post)
        dados = {chave: post.get(chave) for chave in ("texto", "aviso", "versao", "revisao")}
        dados |= {"postado": ja_anotado(self.server.pasta, post), "sem_imagem": not imagem, "parecido": parecido(self.server.pasta, post)}
        dados["aviso_texto"] = _sem_checagem(self.server.pasta, post.get("revisao"))
        dados["impedido"] = marcar.impedimento_a_mao(fila.ler(self.server.pasta), post.get("revisao"))
        dados["aberto"] = marcar.abertos_a_mao(self.server.pasta).get(post.get("revisao"), "")
        if post.get("resposta"):
            dados["resposta"] = {"texto": post["resposta"]["texto"], "sem_imagem": not post["resposta"]["imagem"]}
        return self._json(200, dados)

    def _travar(self, pedido):
        numero, aparelho = pedido.get("post"), str(pedido["aparelho"])
        revisao = numero or carregar(self.server.pasta)[0].get("revisao")
        try:
            conferir = partial(porque_nao_abrir, self.server.pasta, numero, pedido.get("versao"))
            marcar.abrir_a_mao(self.server.pasta, revisao, aparelho, conferir)
        except revisar.Recusa as recusa:
            return self._json(409, {"erro": str(recusa)})
        return self._json(200, {})

    def _endereco_antigo(self, caminho):
        antigo = caminho == "/revisar/" or (caminho == "/" and "post=" not in self.path)
        return endereco_do_app(self.headers.get("Host")) if antigo else ""

    def do_GET(self):
        caminho = self.path.split("?")[0]
        if self._endereco_antigo(caminho):
            return levar(self, self._endereco_antigo(caminho))
        if caminho.startswith("/revisar"):
            return self._revisar(caminho)
        if caminho == "/":
            return self._pagina(PAGINA)
        if caminho not in ("/post.json", "/imagem.png", "/imagem2.png"):
            return self._json(404, {"erro": "não existe"})
        numero = parse_qs(urlsplit(self.path).query).get("post", [None])[0]
        return self._post(caminho, numero)

    def do_POST(self):
        if self.path.startswith("/revisar/") and self.headers.get(CABECALHO) == "1":
            return self._agir()
        if self.path not in ("/ja-postei", "/abri") or self.headers.get(CABECALHO) != "1":
            return self._json(403, {"erro": "pedido recusado"})
        try:
            tamanho = min(int(self.headers.get("Content-Length", 0)), 1000)
            pedido = json.loads(self.rfile.read(tamanho))
            if self.path == "/abri":
                return self._travar(pedido)
            versao, numero = pedido["versao"], pedido.get("post")
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._json(400, {"erro": "pedido ilegível"})
        if not numero and carregar(self.server.pasta)[0].get("segurado"):
            return self._json(409, {"erro": "Este post ainda está em revisão"})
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
