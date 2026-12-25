import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class KitFalso(ThreadingHTTPServer):
    def __init__(self, chave: str = "chave-falsa", formulario: int = 41, porta: int = 0):
        super().__init__(("127.0.0.1", porta), Rota)
        self.chave, self.formulario = chave, formulario
        self.pessoas: dict[str, str] = {}
        self.no_formulario: dict[str, str] = {}
        self.confirmacoes: list[str] = []
        self.recusados: set[str] = set()
        self.falha: int | None = None
        self.sem_email = 422
        self.formularios = {formulario: "skills"}
        self.permissoes = {"/v4/subscribers", "/v4/forms"}
        self.url = f"http://127.0.0.1:{self.server_port}"

    def ligar(self):
        threading.Thread(target=self.serve_forever, args=(0.02,), daemon=True).start()

    def atender(self, rota: str, chave: str | None, corpo: dict) -> int:
        if self.falha:
            return self.falha
        if chave != self.chave:
            return 401
        if "/v4/subscribers" not in self.permissoes:
            return 403
        email = corpo.get("email_address")
        if not email:
            return self.sem_email
        if rota == "/v4/subscribers":
            return self.criar(email, corpo.get("state") or "active")
        formulario = re.fullmatch(r"/v4/forms/(\d+)/subscribers", rota)
        if not formulario or int(formulario[1]) != self.formulario or email not in self.pessoas:
            return 404
        return self.por_no_formulario(email, corpo.get("referrer", ""))

    def criar(self, email: str, estado: str) -> int:
        if email in self.recusados:
            return 422
        novo = email not in self.pessoas
        self.pessoas.setdefault(email, estado)
        return 201 if novo else 200

    def por_no_formulario(self, email: str, veio_de: str) -> int:
        if email in self.no_formulario:
            return 200
        self.no_formulario[email] = veio_de
        if self.pessoas[email] == "inactive":
            self.confirmacoes.append(email)
        return 201


class Rota(BaseHTTPRequestHandler):
    server: KitFalso

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        codigo = self.server.atender(self.path, self.headers.get("X-Kit-Api-Key"), corpo)
        recusado = corpo.get("email_address") in self.server.recusados
        erro = "Email address is invalid" if recusado else "Outro motivo"
        self.responder(codigo, json.dumps({"errors": [erro]}).encode())

    def do_GET(self):
        rota = self.path.partition("?")[0]
        codigo = self.server.falha or (200 if rota == "/v4/forms" and rota in self.server.permissoes else 403)
        if self.headers.get("X-Kit-Api-Key") != self.server.chave:
            codigo = 401
        formularios = [{"id": numero, "name": nome} for numero, nome in self.server.formularios.items()]
        self.responder(codigo, json.dumps({"forms": formularios}).encode())

    def responder(self, codigo: int, corpo: bytes):
        self.send_response(codigo)
        self.send_header("Location", "/desvio")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *_):
        return
