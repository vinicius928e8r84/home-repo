import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from scripts.posts_x import limites

PAGINA, TOKEN, CHAVE = "777", "token-da-pagina", "chave-do-buffer"


class Mundo:
    def __init__(self):
        self.reels, self.videos, self.posts, self.subidas = {}, {}, [], {}
        self.falhas, self.pedidos, self.mensagem, self.depois = {}, [], "", "sent"
        self.quem_entrou = PAGINA
        self.canais = [
            {"id": f"c-{rede}", "name": "itsfromvinicius", "service": rede, "isDisconnected": False, "isLocked": False, "isQueuePaused": False}
            for rede in ("instagram", "tiktok", "linkedin")
        ]

    def no_ar(self, rede):
        if rede == "facebook":
            return [r["description"] for r in self.reels.values() if r["publicado"]]
        return [p["text"] for p in self.posts if p["channelId"] == f"c-{rede}"]


class Atendente(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def responder(self, codigo, dados=None, **cabecalhos):
        corpo = b"" if dados is None else json.dumps(dados).encode()
        self.send_response(codigo)
        for nome, valor in {**cabecalhos, "Content-Length": str(len(corpo))}.items():
            self.send_header(nome.replace("_", "-"), valor)
        self.end_headers()
        self.wfile.write(corpo)

    def cair(self):
        self.close_connection = True
        self.connection.shutdown(2)

    def atender(self):
        mundo, partes = self.server.mundo, urlsplit(self.path)
        self.corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.consulta = {k: v[0] for k, v in parse_qs(partes.query).items()}
        rota = self.rota(partes.path)
        mundo.pedidos.append(rota)
        falhas = mundo.falhas.get(rota) or [None]
        falha = falhas.pop(0)
        if falha == "cai":
            return self.cair()
        if isinstance(falha, tuple):
            return self.responder(*falha)
        feito = getattr(self, rota)(mundo, partes.path)
        return self.cair() if falha == "cai depois" else self.responder(*feito[:2], **(feito[2] if len(feito) > 2 else {}))

    do_GET = do_POST = do_PATCH = do_HEAD = atender

    def rota(self, caminho):
        if caminho.startswith("/graphql"):
            consulta = json.loads(self.corpo)["query"]
            return "buffer_" + re.search(r"\{ ?(\w+)", consulta)[1]
        if caminho.startswith("/uploads"):
            return "tus_" + self.command.lower()
        if caminho.startswith("/video-upload/"):
            return "reel_subir"
        return "reel_" + (json.loads(self.corpo)["upload_phase"] if self.command == "POST" else "ler")

    def reel_start(self, mundo, _):
        numero = f"9{len(mundo.reels)}"
        mundo.reels[numero] = {"bytes": b"", "publicado": False, "description": ""}
        return 200, {"video_id": numero, "upload_url": f"http://{self.headers['Host']}/video-upload/{numero}"}

    def reel_subir(self, mundo, caminho):
        reel = mundo.reels[caminho.split("/")[-1]]
        if self.headers["Authorization"] != f"OAuth {TOKEN}" or int(self.headers["offset"]) != len(reel["bytes"]):
            return 400, {"error": {"code": 100}}
        reel["bytes"] += self.corpo
        return 200, {"success": len(reel["bytes"]) == int(self.headers["file_size"])}

    def reel_finish(self, mundo, _):
        pedido = json.loads(self.corpo)
        if pedido["access_token"] != TOKEN:
            return 400, {"error": {"code": 190}}
        mundo.reels[pedido["video_id"]].update(publicado=pedido["video_state"] == "PUBLISHED", description=pedido["description"])
        return 200, {"success": True}

    def reel_ler(self, mundo, caminho):
        if self.consulta["access_token"] != TOKEN:
            return 400, {"error": {"code": 190}}
        numero = caminho.split("/")[-1]
        if numero == "me":
            return 200, {"id": mundo.quem_entrou}
        if numero == PAGINA:
            return 200, {"id": PAGINA}
        reel = mundo.reels[numero]
        fases = {"uploading_phase": {"status": "in_progress", "bytes_transfered": len(reel["bytes"])}}
        fases["publishing_phase"] = {"status": "complete" if reel["publicado"] else "not_started"}
        return 200, {"status": {"video_status": "ready", **fases}}

    def tus_post(self, mundo, _):
        numero = f"v{len(mundo.subidas)}"
        mundo.subidas[numero] = {"total": int(self.headers["Upload-Length"]), "bytes": b""}
        return 201, None, {"Location": f"/uploads/{numero}"}

    def tus_head(self, mundo, caminho):
        return 200, None, {"Upload_Offset": str(len(mundo.subidas[caminho.split("/")[-1]]["bytes"]))}

    def tus_patch(self, mundo, caminho):
        numero = caminho.split("/")[-1]
        subida = mundo.subidas[numero]
        if int(self.headers["Upload-Offset"]) != len(subida["bytes"]):
            return 409, {}
        subida["bytes"] += self.corpo
        if len(subida["bytes"]) < subida["total"]:
            return 204, None
        mundo.videos[numero] = "ready"
        return 200, {"id": numero, "status": "ready"}

    def buffer_account(self, mundo, _):
        if self.headers["Authorization"] != f"Bearer {CHAVE}":
            return 401, {}
        return 200, {"data": {"account": {"organizations": [{"id": "org"}]}}}

    def buffer_channels(self, mundo, _):
        return 200, {"data": {"channels": mundo.canais}}

    def buffer_assets(self, mundo, _):
        pedidos = json.loads(self.corpo)["variables"]["input"]["ids"]
        return 200, {"data": {"assets": {"edges": [{"node": {"id": v, "status": mundo.videos[v]}} for v in pedidos if v in mundo.videos]}}}

    def buffer_posts(self, mundo, _):
        canais = json.loads(self.corpo)["variables"]["input"]["filter"]["channelIds"]
        achados = [{"node": {c: p[c] for c in ("id", "text", "status")}} for p in mundo.posts if p["channelId"] in canais]
        return 200, {"data": {"posts": {"edges": achados, "pageInfo": {"hasNextPage": False, "endCursor": None}}}}

    def buffer_createPost(self, mundo, _):
        if mundo.mensagem:
            return 200, {"data": {"createPost": {"message": mundo.mensagem}}}
        pedido = json.loads(self.corpo)["variables"]["input"]
        mundo.posts.append(pedido | {"id": f"p{len(mundo.posts)}", "status": mundo.depois})
        return 200, {"data": {"createPost": {"post": {"id": mundo.posts[-1]["id"]}}}}

    def buffer_post(self, mundo, _):
        numero = json.loads(self.corpo)["variables"]["input"]["id"]
        post = next(p for p in mundo.posts if p["id"] == numero)
        erro = {"message": "a rede recusou"} if post["status"] == "error" else None
        return 200, {"data": {"post": {"id": numero, "status": post["status"], "externalLink": f"https://rede/{numero}", "error": erro}}}


def video_medido(**mais):
    sonda = limites.Video(**({"segundos": 30.0, "largura": 1080, "altura": 1920, "quadros": 30.0, "tamanho": 1000} | mais))
    return mock.patch.object(limites, "medir", return_value=sonda)


def ligar():
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Atendente)
    servidor.daemon_threads = True
    servidor.mundo = Mundo()
    threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True).start()
    return servidor, f"http://127.0.0.1:{servidor.server_port}"
