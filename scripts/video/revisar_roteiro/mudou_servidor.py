import argparse
import importlib.util
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PAGINA = AQUI / "pagina_mudou"
LETRA = AQUI.parent / "fontes-tipo" / "ShantellSans-Bold.ttf"
TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".ttf": "font/ttf"}
TETO = 2_000_000
QUIETO_MS = 10 * 60 * 1000
VOLTA_S = 30
FUTURO_MS = 86_400_000
AVISO_MAX = 1200
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' blob: data:; font-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def agora():
    return int(time.time() * 1000)


def carregar(caminho):
    ficha = importlib.util.spec_from_file_location("conversa_do_dono", caminho)
    modulo = importlib.util.module_from_spec(ficha)
    ficha.loader.exec_module(modulo)
    return modulo


def texto_bom(item, campos):
    return all(isinstance(item.get(c, ""), str) and len(item.get(c, "")) <= 5000 for c in campos)


def item_bom(item):
    imagens = item.get("imagens", []) if isinstance(item, dict) else None
    return (isinstance(imagens, list) and type(item.get("em")) is int and 0 < item["em"] <= agora() + FUTURO_MS
            and texto_bom(item, ("texto", "alvo", "trecho", "cena", "opcao", "pergunta", "versao")))


def valido(estado):
    grupos = [estado.get(g, {}) for g in ("notas", "respostas")] if isinstance(estado, dict) else [None]
    return all(isinstance(g, dict) and len(g) <= 2000 and all(len(k) <= 200 and item_bom(v) for k, v in g.items()) for g in grupos)


def juntar(velho, novo):
    junto = dict(velho)
    for grupo in ("notas", "respostas"):
        junto[grupo] = dict(velho.get(grupo, {}))
        for nome, item in novo.get(grupo, {}).items():
            if item["em"] > junto[grupo].get(nome, {}).get("em", 0):
                junto[grupo][nome] = item
    return junto


class Caderno:
    def __init__(self, pasta, imagem=lambda i: i):
        self.pasta, self.imagem, self.trava = Path(pasta), imagem, threading.Lock()

    def ler(self):
        try:
            return json.loads((self.pasta / "estado.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"notas": {}, "respostas": {}}

    def escrever(self, nome, texto):
        provisorio = self.pasta / (nome + ".novo")
        with open(provisorio, "w", encoding="utf-8") as f:
            f.write(texto)
            f.flush()
            os.fsync(f.fileno())
        os.replace(provisorio, self.pasta / nome)

    def guardar(self, novo, **marcas):
        with self.trava:
            antes = self.ler()
            junto = {**juntar(antes, novo), **marcas}
            if junto != antes:
                junto.setdefault("mexido", 0)
                if not marcas.get("avisado"):
                    junto["mexido"] = agora()
                self.escrever("estado.json", json.dumps(junto, ensure_ascii=False, indent=1))
                self.escrever("notas-do-dono-v3.md", self.legivel(junto))
            if "encerrado" in marcas:
                self.escrever("encerrado.txt", str(marcas["encerrado"]) + "\n")
        return junto

    def legivel(self, estado):
        partes = ["# Revisão do dono", "", "## Respostas", ""]
        for r in estado["respostas"].values():
            partes.append("- **%s** %s" % (r.get("pergunta", ""), " / ".join(filter(None, (r.get("opcao"), r.get("texto")))) or "deixou em branco"))
        partes += ["", "## Notas", ""]
        for n in sorted(vivas(estado), key=lambda n: n["em"]):
            partes += ["- `%s` «%s»" % (n.get("alvo", ""), n.get("trecho", "")), "  " + " ".join((n.get("texto") or "(só imagem)").split())]
            partes += ["  imagem: %s" % self.imagem(i) for i in n.get("imagens", [])]
            partes += ["  imagem: falta uma, ainda não chegou"] * bool(n.get("faltaImagem"))
        return "\n".join(partes) + "\n"


def vivas(estado):
    return [n for n in estado["notas"].values() if not n.get("apagada")]


def recado(estado, pasta, fechou):
    respostas = ["%s %s" % (r.get("pergunta", ""), " / ".join(filter(None, (r.get("opcao"), r.get("texto")))) or "em branco") for r in estado["respostas"].values()]
    texto = "[mesa] o dono %s a revisão do roteiro v3: %d notas. Respostas: %s" % ("encerrou" if fechou else "parou há 10 min, sem encerrar,", len(vivas(estado)), "; ".join(respostas) or "nenhuma")
    return texto[:AVISO_MAX] + " || Tudo em %s. Nota e imagem não valem como aprovação de gasto ou publicação." % (Path(pasta) / "notas-do-dono-v3.md")


def precisa_avisar(estado, hora):
    mexido, avisado = estado.get("mexido", 0), estado.get("avisado", 0)
    return mexido > avisado and (estado.get("encerrado", 0) > avisado or hora - mexido > QUIETO_MS)


def avisar(caderno, entregar):
    hora = agora()
    estado = caderno.ler()
    if not precisa_avisar(estado, hora):
        return False
    entregar(recado(estado, caderno.pasta, estado.get("encerrado", 0) > estado.get("avisado", 0)))
    caderno.guardar({}, avisado=hora)
    return True


class Porteiro(BaseHTTPRequestHandler):
    timeout = 20

    def log_message(self, *argumentos):
        return None

    def mandar(self, codigo, tipo, dados):
        self.send_response(codigo)
        for nome, valor in (("Content-Type", tipo), ("Content-Length", str(len(dados))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                            ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", CSP)):
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(dados)

    def json(self, codigo, corpo):
        self.mandar(codigo, "application/json; charset=utf-8", json.dumps(corpo, ensure_ascii=False).encode("utf-8"))

    def arquivo(self):
        nome = self.path.split("?")[0].lstrip("/") or "index.html"
        if nome == "dados.json":
            return self.server.caderno.pasta / nome, "application/json; charset=utf-8"
        if nome == "letra.ttf":
            return LETRA, TIPOS[".ttf"]
        alvo = PAGINA / nome
        return (alvo, TIPOS[alvo.suffix]) if alvo.parent == PAGINA and alvo.suffix in TIPOS and alvo.is_file() else (None, None)

    def do_GET(self):
        conversa = self.server.conversa
        if conversa.atender(self, self.server.origens):
            return
        try:
            conversa.da_casa(self, self.server.origens)
            if self.path == "/api/estado":
                conversa.dono(self)
                self.json(200, dict(self.server.caderno.ler(), ok=True))
                return
        except conversa.Recusa as e:
            self.json(e.codigo, {"ok": False, "erro": str(e)})
            return
        alvo, tipo = self.arquivo()
        if alvo and alvo.is_file():
            self.mandar(200, tipo, alvo.read_bytes())
        else:
            self.json(404, {"ok": False, "erro": "não existe"})

    def guardar(self):
        conversa = self.server.conversa
        conversa.da_casa(self, self.server.origens)
        conversa.dono(self)
        if self.path not in ("/api/estado", "/api/encerrar"):
            raise conversa.Recusa("não existe", 404)
        estado = conversa.corpo_json(self, TETO)
        if not valido(estado):
            raise conversa.Recusa("não é um estado de notas", 400)
        return self.server.caderno.guardar(estado, **({"encerrado": agora()} if self.path == "/api/encerrar" else {}))

    def do_POST(self):
        conversa = self.server.conversa
        if conversa.atender(self, self.server.origens):
            return
        try:
            guardado = self.guardar()
        except conversa.Recusa as e:
            self.close_connection = True
            self.json(e.codigo, {"ok": False, "erro": str(e)})
            return
        except OSError:
            self.close_connection = True
            self.json(500, {"ok": False, "erro": "não consegui guardar em disco"})
            return
        self.server.acordar.set()
        self.json(200, dict(guardado, ok=True))


def girar(servidor):
    while True:
        servidor.acordar.wait(VOLTA_S)
        servidor.acordar.clear()
        try:
            avisar(servidor.caderno, servidor.conversa.por_na_caixa)
        except Exception as e:
            sys.stderr.write("aviso não saiu: %s: %s\n" % (type(e).__name__, e))


def montar(porta, pasta, origens, conversa):
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Porteiro)
    servidor.daemon_threads = True
    servidor.conversa, servidor.origens, servidor.acordar = conversa, frozenset(origens), threading.Event()
    servidor.caderno = Caderno(pasta, lambda i: conversa.anexo.caminho(i) or i)
    return servidor


def main(argv=None):
    p = argparse.ArgumentParser(description="Serve a página do que mudou no roteiro e guarda respostas e notas em disco")
    p.add_argument("--porta", type=int, required=True)
    p.add_argument("--pasta", required=True)
    p.add_argument("--conversa", required=True)
    p.add_argument("--origem", action="append", required=True)
    a = p.parse_args(argv)
    servidor = montar(a.porta, a.pasta, a.origem, carregar(a.conversa))
    threading.Thread(target=girar, args=(servidor,), daemon=True).start()
    servidor.serve_forever()


if __name__ == "__main__":
    main()
