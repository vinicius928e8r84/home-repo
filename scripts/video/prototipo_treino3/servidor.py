from __future__ import annotations

import argparse
import functools
import json
import os
import sys
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from scripts.video.prototipo_treino3 import montar, ouvir

PORTA = 4396
PASSOS = ("grupos", "frase", "ponto", "cena")
GRAVACAO_MINIMA_BYTES = 2000
GRAVACAO_MAXIMA_BYTES = 30_000_000
GUARDADOS = ("/voz/", "/fontes/", "/christopher/voz/", "/christopher/fontes/")
ROTA = "/api/tentativa"


class Treino(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    fila = None
    frases: dict = {}
    pasta = Path()

    def log_message(self, *argumentos):
        pass

    def end_headers(self):
        if not self.path.startswith(GUARDADOS):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def enviar_json(self, codigo: int, corpo: dict) -> None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        endereco = urlparse(self.path)
        if endereco.path != ROTA:
            return super().do_GET()
        estado = self.fila.estado(parse_qs(endereco.query).get("id", [""])[0])
        return self.enviar_json(200 if estado else 404, estado or {"erro": "unknown take"})

    def do_POST(self):
        endereco = urlparse(self.path)
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho > GRAVACAO_MAXIMA_BYTES:
            self.close_connection = True
            return self.enviar_json(413, {"erro": "the take is too long"})
        corpo = self.rfile.read(tamanho)
        if endereco.path != ROTA:
            return self.enviar_json(404, {"erro": "not found"})
        consulta = parse_qs(endereco.query)
        passo, partes = consulta.get("passo", [""])[0], consulta.get("partes", [""])[0]
        try:
            pedidas = ouvir.esperadas(self.frases, partes)
        except ouvir.PedidoInvalido as erro:
            return self.enviar_json(400, {"erro": str(erro)})
        if passo not in PASSOS:
            return self.enviar_json(400, {"erro": "unknown step"})
        if tamanho < GRAVACAO_MINIMA_BYTES:
            return self.enviar_json(400, {"erro": "the take is empty"})
        return self.enviar_json(202, {"id": self.guardar(corpo, passo, partes, pedidas)})

    def guardar(self, corpo: bytes, passo: str, partes: str, pedidas: list[dict]) -> str:
        pasta = self.pasta / "gravacoes"
        pasta.mkdir(parents=True, exist_ok=True)
        base = f"{time.strftime('%Y%m%d-%H%M%S')}-{pedidas[0]['frase']}-{passo}"
        identidade, n = base, 1
        while (pasta / f"{identidade}.webm").exists():
            n += 1
            identidade = f"{base}-{n}"
        gravacao = pasta / f"{identidade}.webm"
        gravacao.write_bytes(corpo)
        self.fila.pedir({
            "id": identidade, "quando": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "gravacao": gravacao,
            "passo": passo, "partes": partes, "esperadas": pedidas,
        })
        return identidade


def ler_dados(saida: Path) -> dict:
    texto = (saida / "dados.js").read_text("utf-8").strip()
    return json.loads(texto[texto.index("{"):].rstrip(";"))


def criar(porta: int, saida: Path, pasta: Path, fila) -> ThreadingHTTPServer:
    Treino.fila, Treino.pasta = fila, pasta
    Treino.frases = ouvir.frases_por_id(ler_dados(saida))
    return ThreadingHTTPServer(("127.0.0.1", porta), functools.partial(Treino, directory=str(saida)))


def main(args: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(prog="python -m scripts.video.prototipo_treino3.servidor", description="Serve o treino v3 montado e ouve as gravações do dono (protótipo descartável).")
    leitor.add_argument("--porta", type=int, default=PORTA)
    leitor.add_argument("--saida", type=Path, default=montar.SAIDA)
    leitor.add_argument("--pasta", type=Path, default=montar.PASTA)
    opcoes = leitor.parse_args(args)
    os.nice(19)
    opcoes.pasta.mkdir(parents=True, exist_ok=True)
    fila = ouvir.Fila(opcoes.pasta / "tentativas.jsonl")
    try:
        servidor = criar(opcoes.porta, opcoes.saida, opcoes.pasta, fila)
    except (OSError, ValueError) as erro:
        sys.stderr.write(f"treino não servido: {erro}\n")
        return 1
    fila.ligar()
    sys.stdout.write(f"treino v3 (protótipo) em http://127.0.0.1:{opcoes.porta}/\n")
    sys.stdout.flush()
    servidor.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
