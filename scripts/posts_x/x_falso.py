import base64
import html
import json
import threading
from datetime import UTC, datetime
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


class _Atendente(BaseHTTPRequestHandler):
    def _responder(self, codigo, corpo):
        self.send_response(codigo)
        self.end_headers()
        self.wfile.write(json.dumps(corpo).encode())

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        rota = "imagem" if self.path.endswith("/media/upload") else "post"
        falhas = self.server.falhas.get(rota)
        falha = falhas.pop(0) if falhas else None
        self.server.pedidos.append((rota, corpo))
        if falha == "cai":
            self.close_connection = True
            return
        if isinstance(falha, tuple):
            return self._responder(falha[0], {"detail": falha[1]})
        if rota == "imagem":
            self.server.imagens.append(sha256(base64.b64decode(corpo["media"])).hexdigest())
            return self._responder(200, {"data": {"id": f"m{len(self.server.imagens)}"}})
        numero = self.server.publicar(corpo)
        if falha == "cai_depois":
            self.close_connection = True
            return
        self._responder(201, {"data": {"id": numero}})

    def do_GET(self):
        desde = parse_qs(urlsplit(self.path).query)["start_time"][0]
        self.server.pedidos.append(("leitura", desde))
        if self.server.falhas.get("leitura"):
            return self._responder(self.server.falhas["leitura"].pop(0), {})
        achados = [p for p in reversed(self.server.no_ar) if p["created_at"] >= desde]
        self._responder(200, {"data": achados, "meta": {"result_count": len(achados)}})

    def log_message(self, *_):
        pass


class XFalso(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Atendente)
        self.pedidos, self.no_ar, self.imagens, self.falhas = [], [], [], {}
        self.agora = None
        self.base = f"http://127.0.0.1:{self.server_port}/2"
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()

    def publicar(self, corpo):
        numero = str(len(self.no_ar) + 1)
        texto = html.escape(corpo["text"], quote=False)
        if "media" in corpo:
            texto += " https://t.co/imagem"
        quando = (self.agora or datetime.now(UTC)).astimezone(UTC)
        self.no_ar.append({"id": numero, "text": texto, "created_at": f"{quando:%Y-%m-%dT%H:%M:%SZ}"})
        return numero

    def postados(self):
        return [corpo for rota, corpo in self.pedidos if rota == "post"]

    def fechar(self):
        self.shutdown()
        self.server_close()
