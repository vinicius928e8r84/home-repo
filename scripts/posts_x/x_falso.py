import base64
import html
import json
import re
import threading
import unicodedata
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

LINK = re.compile(r"(?:https?://\S+?|\b(?:[\w-]+\.)+(?:com|br|ai|xyz)\b(?:[/?#]\S*?)?)(?=[.,;:!?]*(?:\s|$))")


ROTAS = {
    "/media/upload": "imagem",
    "/media/upload/initialize": "video_inicio",
    "/append": "video_pedaco",
    "/finalize": "video_fim",
}


class _Atendente(BaseHTTPRequestHandler):
    def _responder(self, codigo, corpo):
        self.send_response(codigo)
        self.end_headers()
        self.wfile.write(json.dumps(corpo).encode())

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        rota = next((nome for fim, nome in ROTAS.items() if self.path.endswith(fim)), "post")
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
        if rota == "video_inicio":
            self.server.videos.append(b"")
            return self._responder(200, {"data": {"id": f"v{len(self.server.videos)}"}})
        if rota == "video_pedaco":
            self.server.videos[-1] += base64.b64decode(corpo["media"])
            return self._responder(200, {"data": {}})
        if rota == "video_fim":
            return self._responder(200, self.server.andamento())
        numero = self.server.publicar(corpo)
        if falha == "cai_depois":
            self.close_connection = True
            return
        self._responder(201, {"data": {"id": numero}})

    def do_GET(self):
        consulta = parse_qs(urlsplit(self.path).query)
        if consulta.get("command") == ["STATUS"]:
            self.server.pedidos.append(("andamento", consulta["media_id"][0]))
            return self._responder(200, self.server.andamento())
        desde, cabem = consulta["start_time"][0], int(consulta["max_results"][0])
        self.server.pedidos.append(("leitura", desde))
        if self.server.falhas.get("leitura"):
            return self._responder(self.server.falhas["leitura"].pop(0), {})
        achados = [p for p in reversed(self.server.no_ar) if p["created_at"] >= desde and self.server.ja_aparece(p)]
        inicio = int(consulta.get("pagination_token", ["0"])[0])
        achados, resto = achados[inicio : inicio + cabem], achados[inicio + cabem :]
        meta = {"result_count": len(achados)}
        if resto:
            meta["next_token"] = str(inicio + cabem)
        if "replies" in consulta.get("exclude", [""])[0]:
            achados = [p for p in achados if not p.get("resposta")]
        self._responder(200, {"data": achados, "meta": meta})

    def log_message(self, *_):
        pass


class XFalso(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Atendente)
        self.pedidos, self.no_ar, self.imagens, self.falhas = [], [], [], {}
        self.agora, self.atraso = None, timedelta(0)
        self.videos, self.processamento = [], []
        self.base = f"http://127.0.0.1:{self.server_port}/2"
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()

    def publicar(self, corpo):
        numero = str(len(self.no_ar) + 1)
        texto = LINK.sub(f"https://t.co/{numero}x", unicodedata.normalize("NFC", corpo["text"]))
        texto = html.escape(texto, quote=False)
        if "media" in corpo:
            texto += f" https://t.co/{numero}m"
        quando = (self.agora or datetime.now(UTC)).astimezone(UTC)
        post = {"id": numero, "text": texto, "created_at": f"{quando:%Y-%m-%dT%H:%M:%SZ}"}
        self.no_ar.append(post | ({"resposta": True} if "reply" in corpo else {}))
        return numero

    def ja_aparece(self, post):
        return not self.atraso or datetime.fromisoformat(post["created_at"]) + self.atraso <= self.agora

    def andamento(self):
        situacao = self.processamento.pop(0) if self.processamento else "succeeded"
        return {"data": {"processing_info": {"state": situacao, "check_after_secs": 0}}}

    def postados(self):
        return [corpo for rota, corpo in self.pedidos if rota == "post"]

    def fechar(self):
        self.shutdown()
        self.server_close()
