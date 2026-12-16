import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from scripts.video.prototipo_treino import comparar, config, escuta

TIPOS = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8", ".mp3": "audio/mpeg", ".webm": "audio/webm", ".woff2": "font/woff2",
    ".png": "image/png", ".svg": "image/svg+xml",
}
SEM_CACHE = (".html", ".css", ".mjs", ".json")
PAGINAS = {"/": "index.html", "/voto": "voto.html"}
PASTAS = (
    (re.compile(r"/web/([\w-]+\.(?:html|css|mjs|svg))"), lambda: config.WEB),
    (re.compile(r"/(dados\.json)"), lambda: config.PASTA),
    (re.compile(r"/voz/([\w-]+\.mp3)"), lambda: config.caminho("voz")),
    (re.compile(r"/fontes/([\w-]+\.woff2)"), lambda: config.caminho("fontes")),
    (re.compile(r"/capturas/([\w-]+\.png)"), lambda: config.caminho("capturas")),
    (re.compile(r"/gravacoes/([\w-]+\.webm)"), lambda: config.caminho("gravacoes")),
)
FAIXA = re.compile(r"bytes=(\d*)-(\d*)")
VARIANTES = ("a", "b", "c")


def arquivo_da_rota(rota):
    if rota in PAGINAS:
        return os.path.join(config.WEB, PAGINAS[rota])
    for padrao, pasta in PASTAS:
        achado = padrao.fullmatch(rota)
        if achado:
            return os.path.join(pasta(), achado.group(1))
    return None


def pedaco(cabecalho, tamanho):
    achado = FAIXA.fullmatch(cabecalho or "")
    if not achado or not (achado.group(1) or achado.group(2)):
        return None
    if not achado.group(1):
        return max(0, tamanho - int(achado.group(2))), tamanho - 1
    inicio = int(achado.group(1))
    fim = min(int(achado.group(2)), tamanho - 1) if achado.group(2) else tamanho - 1
    return (inicio, fim) if inicio <= fim else None


def inteiro(consulta, chave, padrao):
    valor = consulta.get(chave, [str(padrao)])[0]
    return int(valor) if valor.isdigit() else None


def frases_por_id(dados):
    return {f["id"]: f for c in dados["cenas"] for p in c["pontos"] for f in p["frases"]}


def ler_dados():
    with open(config.caminho("dados.json"), encoding="utf-8") as arquivo:
        return json.load(arquivo)


def linhas_de(nome):
    destino = config.caminho(nome)
    if not os.path.exists(destino):
        return []
    with open(destino, encoding="utf-8") as arquivo:
        return [json.loads(linha) for linha in arquivo if linha.strip()]


class Treino(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    fila = None
    frases = {}

    def log_message(self, *argumentos):
        pass

    def cabecalhos(self, codigo, tipo, tamanho, extras=()):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(tamanho))
        for nome, valor in extras:
            self.send_header(nome, valor)
        self.end_headers()

    def escrever(self, dados):
        if self.command != "HEAD":
            self.wfile.write(dados)

    def enviar_json(self, codigo, corpo):
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.cabecalhos(codigo, TIPOS[".json"], len(dados), [("Cache-Control", "no-store")])
        self.escrever(dados)

    def enviar_arquivo(self, destino):
        extensao = os.path.splitext(destino)[1]
        with open(destino, "rb") as arquivo:
            corpo = arquivo.read()
        cache = "no-store" if extensao in SEM_CACHE else "max-age=3600"
        extras = [("Accept-Ranges", "bytes"), ("Cache-Control", cache)]
        faixa = pedaco(self.headers.get("Range"), len(corpo))
        if faixa is None:
            self.cabecalhos(200, TIPOS[extensao], len(corpo), extras)
            self.escrever(corpo)
            return
        inicio, fim = faixa
        extras.append(("Content-Range", f"bytes {inicio}-{fim}/{len(corpo)}"))
        self.cabecalhos(206, TIPOS[extensao], fim - inicio + 1, extras)
        self.escrever(corpo[inicio:fim + 1])

    def do_GET(self):
        endereco = urlparse(self.path)
        consulta = parse_qs(endereco.query)
        if endereco.path == "/api/tentativa":
            estado = self.fila.estado(consulta.get("id", [""])[0])
            return self.enviar_json(200 if estado else 404, estado or {"erro": "tentativa desconhecida"})
        if endereco.path == "/api/tentativas":
            return self.enviar_json(200, escuta.guardadas())
        if endereco.path == "/api/votos":
            return self.enviar_json(200, linhas_de("votos.jsonl"))
        destino = arquivo_da_rota(endereco.path)
        if destino is None or not os.path.isfile(destino):
            return self.enviar_json(404, {"erro": "não existe"})
        return self.enviar_arquivo(destino)

    do_HEAD = do_GET

    def corpo(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(tamanho) if 0 < tamanho <= config.GRAVACAO_MAXIMA_BYTES else b""

    def do_POST(self):
        endereco = urlparse(self.path)
        corpo = self.corpo()
        if endereco.path == "/api/tentativa":
            return self.receber_tentativa(parse_qs(endereco.query), corpo)
        if endereco.path == "/api/voto":
            return self.receber_voto(corpo)
        return self.enviar_json(404, {"erro": "não existe"})

    def receber_tentativa(self, consulta, corpo):
        frase = self.frases.get(consulta.get("frase", [""])[0])
        if frase is None:
            return self.enviar_json(400, {"erro": "frase desconhecida"})
        de = inteiro(consulta, "de", 0)
        ate = inteiro(consulta, "ate", len(frase["palavras"]))
        if not comparar.faixa_valida(frase, de, ate):
            return self.enviar_json(400, {"erro": "trecho fora da frase"})
        if len(corpo) < config.GRAVACAO_MINIMA_BYTES:
            return self.enviar_json(400, {"erro": "gravação vazia"})
        quando = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        identidade = f"{time.strftime('%Y%m%d-%H%M%S')}-{frase['id']}-{de}-{ate}"
        os.makedirs(config.caminho("gravacoes"), exist_ok=True)
        gravacao = config.caminho("gravacoes", identidade + ".webm")
        with open(gravacao, "wb") as arquivo:
            arquivo.write(corpo)
        self.fila.pedir({"id": identidade, "quando": quando, "gravacao": gravacao, "frase": frase, "faixa": (de, ate)})
        return self.enviar_json(202, {"id": identidade})

    def receber_voto(self, corpo):
        try:
            voto = json.loads(corpo.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return self.enviar_json(400, {"erro": "voto ilegível"})
        if not isinstance(voto, dict) or voto.get("variante") not in VARIANTES:
            return self.enviar_json(400, {"erro": "variante desconhecida"})
        linha = {
            "quando": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "variante": voto["variante"],
            "comentario": str(voto.get("comentario") or "")[:2000],
        }
        with open(config.caminho("votos.jsonl"), "a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(linha, ensure_ascii=False) + "\n")
        return self.enviar_json(200, linha)


def criar(porta, fila):
    Treino.fila = fila
    Treino.frases = frases_por_id(ler_dados())
    return ThreadingHTTPServer(("127.0.0.1", porta), Treino)


def main(argumentos):
    porta = int(argumentos[0]) if argumentos else config.PORTA
    os.nice(19)
    fila = escuta.Fila()
    fila.ligar()
    servidor = criar(porta, fila)
    sys.stdout.write(f"treino v2 (protótipo) em http://127.0.0.1:{porta}/\n")
    sys.stdout.flush()
    servidor.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
