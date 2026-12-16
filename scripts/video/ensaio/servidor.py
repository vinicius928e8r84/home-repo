import argparse
import json
import os
import re
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
from urllib.parse import parse_qs, urlparse

from scripts.video import transcricao
from scripts.video.ensaio import conferencia, config, ordem, preparar, tentativa

WEB = os.path.join(os.path.dirname(__file__), "web")
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".mp3": "audio/mpeg"}
EXTENSAO_DO_ENVIO = {"audio/webm": ".webm", "audio/ogg": ".ogg", "audio/wav": ".wav", "audio/mp4": ".m4a"}
LIMITE_DO_ENVIO = 40 * 1024 * 1024
NOME_SEGURO = re.compile(r"^[\w.-]+$")
FECHADA = "<!doctype html><meta charset=utf-8><title>Ensaio fechado</title><h1>A página de ensaio está fechada</h1><p>As fatias abaixo não foram conferidas:</p><ul>{itens}</ul>"


class Ensaio:
    def __init__(self, pasta, parte, quem):
        self.pasta, self.parte, self.quem = pasta, parte, quem
        self.motor = None
        self.trava = threading.Lock()

    def dados(self):
        with open(os.path.join(self.pasta, preparar.ARQUIVO), encoding="utf-8") as arquivo:
            return json.load(arquivo)

    def falhas(self):
        try:
            return conferencia.conferir(self.dados(), self.pasta)
        except (OSError, ValueError, KeyError) as erro:
            return [f"não consegui ler {preparar.ARQUIVO}: {erro}"]

    def carga(self):
        dados = self.dados()
        linhas = ordem.linhas_da_serie(self.parte)
        trechos = [{**t, "jeitos": {j: {k: v for k, v in d.items() if k != "cortes"} for j, d in t["jeitos"].items()}} for t in dados["trechos"]]
        return {"trechos": trechos, "ordem": ordem.ordenar(trechos, linhas), "jeitos": list(config.JEITOS), "diferenca": dados.get("diferenca_entre_jeitos")}

    def medir(self, arquivo, plano):
        with self.trava:
            if self.motor is None:
                self.motor = transcricao.carregar_modelo(transcricao.THREADS)
            return tentativa.medir_arquivo(arquivo, plano, self.motor)


def faixa_pedida(cabecalho, tamanho):
    achou = re.match(r"bytes=(\d*)-(\d*)$", cabecalho or "")
    if not achou:
        return None
    inicio = int(achou.group(1)) if achou.group(1) else tamanho - int(achou.group(2) or 0)
    fim = int(achou.group(2)) if achou.group(1) and achou.group(2) else tamanho - 1
    return (inicio, min(fim, tamanho - 1)) if 0 <= inicio <= fim else None


class Tratador(BaseHTTPRequestHandler):
    ensaio = None

    def log_message(self, formato, *argumentos):
        return

    def enviar(self, codigo, corpo, tipo="application/json; charset=utf-8", extras=()):
        dados = corpo if isinstance(corpo, bytes) else corpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        for chave, valor in extras:
            self.send_header(chave, valor)
        self.end_headers()
        self.wfile.write(dados)

    def json(self, codigo, objeto):
        self.enviar(codigo, json.dumps(objeto, ensure_ascii=False))

    def arquivo(self, caminho):
        if not os.path.isfile(caminho):
            return self.json(404, {"erro": "não achei o arquivo"})
        with open(caminho, "rb") as aberto:
            dados = aberto.read()
        faixa = faixa_pedida(self.headers.get("Range"), len(dados))
        tipo = TIPOS.get(os.path.splitext(caminho)[1], "application/octet-stream")
        if faixa:
            return self.enviar(206, dados[faixa[0]:faixa[1] + 1], tipo, [("Content-Range", f"bytes {faixa[0]}-{faixa[1]}/{len(dados)}"), ("Accept-Ranges", "bytes")])
        return self.enviar(200, dados, tipo, [("Accept-Ranges", "bytes")])

    def do_GET(self):
        caminho = urlparse(self.path).path
        falhas = self.ensaio.falhas()
        if falhas:
            itens = "".join(f"<li>{escape(f)}</li>" for f in falhas[:60])
            return self.enviar(409, FECHADA.format(itens=itens), TIPOS[".html"])
        if caminho == "/api/ensaio":
            return self.json(200, self.ensaio.carga())
        return self.estatico(caminho)

    def estatico(self, caminho):
        nome = caminho.removeprefix("/audio/").removeprefix("/web/") if caminho != "/" else "index.html"
        if not NOME_SEGURO.match(nome):
            return self.json(404, {"erro": "não achei"})
        pasta = os.path.join(self.ensaio.pasta, "audio") if caminho.startswith("/audio/") else WEB
        return self.arquivo(os.path.join(pasta, nome))

    def do_POST(self):
        consulta = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        if urlparse(self.path).path != "/api/tentativa" or self.ensaio.falhas():
            return self.json(404, {"erro": "não achei"})
        tamanho = int(self.headers.get("Content-Length") or 0)
        if not 0 < tamanho <= LIMITE_DO_ENVIO:
            return self.json(413, {"erro": "o áudio veio vazio ou grande demais"})
        corpo = self.rfile.read(tamanho)
        tipo = (self.headers.get("Content-Type") or "").split(";")[0]
        self.json(*responder(self.ensaio, consulta, corpo, EXTENSAO_DO_ENVIO.get(tipo, ".webm")))


def responder(ensaio, consulta, corpo, extensao):
    try:
        plano = tentativa.plano_da_tentativa(ensaio.dados()["trechos"], consulta)
    except (ValueError, IndexError) as erro:
        return 400, {"erro": str(erro)}
    with tempfile.TemporaryDirectory(prefix="video-ensaio-") as pasta:
        resultado = ensaio.medir(tentativa.gravar_bruto(corpo, pasta, extensao), plano)
    contexto = {**consulta, "fatia": plano["fatia"], "termo": (plano.get("termos") or [None])[0]}
    contexto.pop("indice", None)
    linha, erros = tentativa.linha_da_tentativa(ensaio.parte, ensaio.quem, contexto, resultado)
    if erros:
        return 422, {"erro": "; ".join(erros)}
    return 200, {"linha": linha, "ouvido": resultado[2], "prosodia": resultado[1], "medidas": resultado[0]}


def criar_servidor(ensaio, host, porta):
    tratador = type("TratadorDoEnsaio", (Tratador,), {"ensaio": ensaio})
    return ThreadingHTTPServer((host, porta), tratador)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.video ensaio servir", description="serve a página de ensaio")
    parser.add_argument("--pasta", required=True, help="pasta do ensaio: fatias.json e audio/")
    parser.add_argument("--parte", required=True, help="pasta da parte, onde cada tentativa vira uma linha do registro.jsonl")
    parser.add_argument("--porta", type=int, default=4392)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--quem", default="dono")
    args = parser.parse_args(argv)
    ensaio = Ensaio(os.path.abspath(args.pasta), os.path.abspath(args.parte), args.quem)
    falhas = ensaio.falhas()
    if falhas:
        sys.stderr.write("a página de ensaio não abre: há fatias sem conferir\n")
        sys.stderr.write("".join(f"  {f}\n" for f in falhas[:30]))
        return 1
    criar_servidor(ensaio, args.host, args.porta).serve_forever()
    return 0
