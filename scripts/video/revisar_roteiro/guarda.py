import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORTA = 4389
PASTA = os.path.expanduser("~/video-dados/revisao-de-roteiro")
NOME = re.compile(r"/([a-z0-9-]{1,120})")
TETO = 2_000_000
ORIGEM_DO_LAVISH = "null"
ASSINATURA = "guarda-de-notas-do-roteiro"
ESPERA_S = 5
UM_DIA_MS = 86_400_000
TEXTOS_DA_NOTA = ("id", "tipo", "texto", "cena", "titulo")
TRAVA = threading.Lock()


def pasta_padrao():
    return Path(os.environ.get("ROTEIRO_GUARDA_PASTA", PASTA))


def porta_padrao():
    return int(os.environ.get("ROTEIRO_GUARDA_PORTA", PORTA))


def mais_novo(a, b):
    return b if a is None or b.get("em", 0) > a.get("em", 0) else a


def juntar(velho, novo):
    junto = {}
    for grupo in ("notas", "cenas"):
        junto[grupo] = dict(velho.get(grupo, {}))
        for nome, valor in novo.get(grupo, {}).items():
            junto[grupo][nome] = mais_novo(junto[grupo].get(nome), valor)
    junto["enviado"] = max(velho.get("enviado", 0), novo.get("enviado", 0))
    return junto


def hora_boa(valor):
    return isinstance(valor, (int, float)) and 0 <= valor <= time.time() * 1000 + UM_DIA_MS


def pedaco_bom(pedaco):
    return isinstance(pedaco, dict) and all(isinstance(pedaco.get(c), str) for c in ("u", "texto")) and all(isinstance(pedaco.get(c), int) for c in ("de", "ate"))


def nota_boa(nota):
    return (isinstance(nota, dict) and hora_boa(nota.get("em")) and all(isinstance(nota.get(c), str) for c in TEXTOS_DA_NOTA)
            and isinstance(nota.get("pedacos"), list) and all(pedaco_bom(p) for p in nota["pedacos"]))


def cena_boa(cena):
    return isinstance(cena, dict) and hora_boa(cena.get("em")) and isinstance(cena.get("ok"), bool) and isinstance(cena.get("sha"), str)


def valido(estado):
    if not isinstance(estado, dict) or not hora_boa(estado.get("enviado", 0)):
        return False
    grupos = ((estado.get("notas", {}), nota_boa), (estado.get("cenas", {}), cena_boa))
    return all(isinstance(grupo, dict) and all(serve(v) for v in grupo.values()) for grupo, serve in grupos)


def ler(pasta, nome):
    arquivo = Path(pasta) / f"{nome}.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.is_file() else {}


def ler_ou_vazio(pasta, nome):
    try:
        return ler(pasta, nome)
    except ValueError:
        return {}


def por_de_lado_o_estragado(pasta, nome):
    try:
        ler(pasta, nome)
    except ValueError:
        os.replace(Path(pasta) / f"{nome}.json", Path(pasta) / f"{nome}.estragado-{time.time_ns()}")


def guardar(pasta, nome, novo):
    with TRAVA:
        por_de_lado_o_estragado(pasta, nome)
        junto = juntar(ler(pasta, nome), novo)
        Path(pasta).mkdir(parents=True, exist_ok=True)
        provisorio = Path(pasta) / f"{nome}.novo"
        provisorio.write_text(json.dumps(junto, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(provisorio, Path(pasta) / f"{nome}.json")
    return junto


def pendentes(estado):
    enviado = estado.get("enviado", 0)
    return [n for n in estado.get("notas", {}).values() if not n.get("apagada") and n["em"] > enviado]


class Porteiro(BaseHTTPRequestHandler):
    def log_message(self, *argumentos):
        return None

    def responder(self, codigo, corpo):
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", ORIGEM_DO_LAVISH)
        self.end_headers()
        self.wfile.write(dados)

    def nome(self):
        achou = NOME.fullmatch(self.path)
        if self.headers.get("Origin", ORIGEM_DO_LAVISH) != ORIGEM_DO_LAVISH or not achou:
            self.responder(404, {"erro": "não existe"})
            return None
        return achou.group(1)

    def do_GET(self):
        if self.path == "/":
            self.responder(200, {"sou": ASSINATURA})
            return
        nome = self.nome()
        if nome:
            self.responder(200, ler_ou_vazio(self.server.pasta, nome))

    def do_POST(self):
        nome = self.nome()
        if not nome:
            return
        declarado = self.headers.get("Content-Length") or "0"
        if not (declarado.isascii() and declarado.isdigit()):
            self.close_connection = True
            self.responder(400, {"erro": "tamanho inválido"})
            return
        tamanho = int(declarado)
        if tamanho > TETO:
            self.close_connection = True
            self.responder(413, {"erro": "grande demais"})
            return
        try:
            novo = json.loads(self.rfile.read(tamanho))
        except ValueError:
            novo = None
        if not valido(novo):
            self.responder(400, {"erro": "não é um estado de notas"})
            return
        self.responder(200, guardar(self.server.pasta, nome, novo))


def servidor(endereco, porta, pasta):
    feito = ThreadingHTTPServer((endereco, porta), Porteiro)
    feito.daemon_threads = True
    feito.pasta = Path(pasta)
    return feito


def vivo(porta, endereco="127.0.0.1"):
    try:
        with urllib.request.urlopen(f"http://{endereco}:{porta}/", timeout=2) as resposta:
            return json.load(resposta).get("sou") == ASSINATURA
    except (OSError, ValueError, urllib.error.URLError):
        return False


def enderecos():
    try:
        feito = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, check=False, timeout=ESPERA_S)
    except (OSError, subprocess.TimeoutExpired):
        return ["127.0.0.1"]
    return ["127.0.0.1", *feito.stdout.split()[:1]]


def ligar(porta):
    if vivo(porta):
        return True
    raiz = Path(__file__).resolve().parents[3]
    subprocess.Popen([sys.executable, "-m", "scripts.video.revisar_roteiro.guarda", "--porta", str(porta)], cwd=raiz,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(ESPERA_S * 10):
        if vivo(porta):
            return True
        time.sleep(0.1)
    return False


def main(argv=None):
    p = argparse.ArgumentParser(description="Guarda em disco as notas da página de revisar o roteiro, para não sumirem ao fechar a aba")
    p.add_argument("--porta", type=int, default=porta_padrao())
    p.add_argument("--pasta", default=str(pasta_padrao()))
    args = p.parse_args(argv)
    servidores = [servidor(e, args.porta, args.pasta) for e in enderecos()]
    for outro in servidores[1:]:
        threading.Thread(target=outro.serve_forever, daemon=True).start()
    servidores[0].serve_forever()


if __name__ == "__main__":
    main()
