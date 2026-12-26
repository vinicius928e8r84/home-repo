import json
import re
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

CANAL = "UCfalso"


class Mundo:
    def __init__(self):
        self.canal = {
            "id": CANAL, "snippet": {"title": "Canal falso"}, "status": {"longUploadsStatus": "allowed"},
            "contentDetails": {"relatedPlaylists": {"uploads": "UUfalso"}},
        }
        self.sessoes, self.videos, self.legendas, self.pedidos, self.falhas = {}, {}, {}, [], []
        self.corpos, self.tokens, self.token_recusado = [], 0, None
        self.troca = {"access_token": "acesso-1", "expires_in": 3600}

    def falha(self, metodo, caminho):
        for item in self.falhas:
            if item[:2] == (metodo, caminho):
                self.falhas.remove(item)
                return item[2]
        return None

    def montar(self, sessao, situacao):
        dados = sessao["recurso"]
        return {
            "id": sessao["id"], "snippet": {**dados["snippet"], "channelId": CANAL, "publishedAt": sessao["aberta"]},
            "status": {"privacyStatus": "public", **dados["status"], "uploadStatus": situacao},
            "contentDetails": {"hasCustomThumbnail": False},
        }

    def criar_video(self, sessao):
        pronto = self.montar(sessao, "processed")
        self.videos[pronto["id"]] = {**pronto, "bytes": bytes(sessao["bytes"])}
        sessao["video"] = pronto["id"]
        return pronto["id"]

    def listados(self):
        subindo = [self.montar(s, "uploaded") for s in self.sessoes.values() if s["bytes"] and not s["video"]]
        return {**{v["id"]: v for v in subindo}, **self.videos}


class Atendente(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def responder(self, codigo, dados=None, **cabecalhos):
        corpo = json.dumps(dados or {}).encode()
        self.send_response(codigo)
        for nome, valor in {**cabecalhos, "Content-Length": str(len(corpo))}.items():
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(corpo)

    def atender(self):
        mundo, partes = self.server.mundo, urlsplit(self.path)
        self.consulta = {k: v[0] for k, v in parse_qs(partes.query).items()}
        self.corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        mundo.pedidos.append((self.command, partes.path))
        falha = mundo.falha(self.command, partes.path)
        if isinstance(falha, int):
            return self.responder(falha)
        rota = getattr(self, "rota_" + re.sub(r"\W", "_", partes.path.replace("/upload", "").replace("/youtube/v3/", "")) + "_" + self.command.lower())
        if partes.path != "/token" and self.headers["Authorization"] == f"Bearer {mundo.token_recusado}":
            return self.responder(401)
        rota(mundo)

    do_GET = do_POST = do_PUT = atender

    def rota__token_post(self, mundo):
        mundo.tokens += 1
        mundo.corpos.append(parse_qs(self.corpo.decode()))
        codigo = 400 if "error" in mundo.troca else 200
        self.responder(codigo, {**mundo.troca, "access_token": f"acesso-{mundo.tokens}"})

    def rota_channels_get(self, mundo):
        self.responder(200, {"items": [mundo.canal] if mundo.canal else []})

    def rota_playlistItems_get(self, mundo):
        listados = mundo.listados()
        if not listados:
            return self.responder(404)
        self.responder(200, {"items": [{"snippet": {"title": v["snippet"]["title"], "resourceId": {"videoId": k}}} for k, v in listados.items()]})

    def rota_videos_get(self, mundo):
        achado = mundo.listados().get(self.consulta["id"])
        self.responder(200, {"items": [{k: v for k, v in achado.items() if k != "bytes"}] if achado else []})

    def rota_captions_get(self, mundo):
        self.responder(200, {"items": mundo.legendas.get(self.consulta["videoId"], [])})

    def rota_videos_post(self, mundo):
        nome = f"s{len(mundo.sessoes) + 1}"
        mundo.sessoes[nome] = {"recurso": json.loads(self.corpo), "bytes": bytearray(), "video": None, "id": f"video{len(mundo.sessoes) + 1}", "aberta": datetime.now(UTC).isoformat()}
        self.responder(200, Location=f"http://{self.headers['Host']}/upload/youtube/v3/videos?upload_id={nome}")

    def mudar_video(self, mundo):
        pedido = json.loads(self.corpo)
        guardado = mundo.videos[pedido["id"]]["status"]
        mundo.videos[pedido["id"]]["status"] = {"uploadStatus": guardado["uploadStatus"], **pedido["status"]}
        self.quebrar_ou(200, {"id": pedido["id"]})

    def rota_videos_put(self, mundo):
        if "upload_id" not in self.consulta:
            return self.mudar_video(mundo)
        sessao = mundo.sessoes.get(self.consulta["upload_id"])
        if sessao is None:
            return self.responder(404)
        faixa, total = self.headers["Content-Range"].removeprefix("bytes ").split("/")
        if faixa != "*" and int(faixa.split("-")[0]) != len(sessao["bytes"]):
            return self.responder(400)
        sessao["bytes"] += self.corpo
        if len(sessao["bytes"]) == int(total):
            video = sessao["video"] or mundo.criar_video(sessao)
            return self.quebrar_ou(200, {"id": video})
        self.quebrar_ou(308, {}, **({"Range": f"bytes=0-{len(sessao['bytes']) - 1}"} if sessao["bytes"] else {}))

    def quebrar_ou(self, codigo, dados, **cabecalhos):
        if self.server.mundo.falha("RESPOSTA", urlsplit(self.path).path):
            self.close_connection = True
            return self.connection.shutdown(2)
        return self.responder(codigo, dados, **cabecalhos)

    def rota_thumbnails_set_post(self, mundo):
        mundo.videos[self.consulta["videoId"]]["contentDetails"]["hasCustomThumbnail"] = True
        self.responder(200, {"items": [{}]})

    def rota_captions_post(self, mundo):
        limite = self.headers["Content-Type"].split("boundary=")[1].encode()
        partes = self.corpo.split(b"--" + limite)
        recurso = json.loads(partes[1].split(b"\r\n\r\n", 1)[1])["snippet"]
        srt = partes[2].split(b"\r\n\r\n", 1)[1][:-2]
        mundo.legendas.setdefault(recurso["videoId"], []).append({"snippet": {**recurso, "trackKind": "standard", "status": "serving"}, "srt": srt.decode()})
        self.quebrar_ou(200, {"id": "legenda"})


def ligar():
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Atendente)
    servidor.daemon_threads = True
    servidor.mundo = Mundo()
    threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True).start()
    return servidor, f"http://127.0.0.1:{servidor.server_port}"
