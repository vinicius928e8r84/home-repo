import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

D = "ex.localhost"
CONTA = "/cf/accounts/c1/registrar/"
CATALOGO = {"category": "DOMAIN", "name": ".localhost domain"}


class Loja:
    def __init__(self, **opcoes):
        self.opcoes = dict({"hostinger": 1999, "cloudflare": "8.00", "dolar": "5.00", "livre": True, "resposta_cf": 201, "estado_cf": "succeeded"}, **opcoes)
        self.chamadas, self.nossos, self.renova, self.dns, self.zona = [], set(), True, [], []

    def compras(self):
        return [c[1] for c in self.chamadas if c[0] == "POST" and c[1] in ("/api/domains/v1/portfolio", CONTA + "registrations")]

    def responder(self, metodo, caminho, corpo):
        if caminho == "/cambio":
            return 200, {"USDBRL": {"ask": self.opcoes["dolar"]}}
        return self.cloudflare(metodo, caminho, corpo) if caminho.startswith("/cf") else self.hostinger(metodo, caminho, corpo)

    def hostinger(self, metodo, caminho, corpo):
        if self.opcoes.get("hostinger_fora"):
            return 500, {}
        if (metodo, caminho) == ("POST", "/api/domains/v1/portfolio"):
            self.nossos.add("hostinger")
            return self.opcoes.get("resposta_hostinger", (200, {"id": 1, "subscription_id": "s1", "status": "completed"}))
        if metodo == "DELETE" and "/dns/" in caminho:
            self.zona = [z for z in self.zona if {"name": z["name"], "type": z["type"]} not in corpo["filters"]]
        elif metodo == "DELETE":
            self.renova = False
        if metodo == "PUT" and "/dns/" in caminho:
            self.zona = [z for z in self.zona if z["type"] != "A"] + corpo["zone"]
        preco = {"id": "i1", "currency": "BRL", "price": 9999, "first_period_price": self.opcoes["hostinger"], "period": 1, "period_unit": "year"}
        fixas = {
            "/api/domains/v1/portfolio": [{"domain": D}] if "hostinger" in self.nossos and not self.opcoes.get("portfolio_atrasado") else [],
            "/api/domains/v1/availability": [{"domain": D, "is_available": self.opcoes["livre"]}],
            "/api/billing/v1/catalog": [dict(CATALOGO, prices=[preco])],
            "/api/billing/v1/payment-methods": [{"id": 1}],
            "/api/domains/v1/whois": [{"tld": "localhost"}],
            "/api/billing/v1/subscriptions": [{"id": "s1", "name": D, "is_auto_renewed": self.renova}],
            "/api/domains/v1/portfolio/" + D: {"is_privacy_protected": True},
            "/api/dns/v1/zones/" + D: self.zona,
        }
        return 200, fixas.get(caminho, {})

    def cloudflare(self, metodo, caminho, corpo):
        if caminho == CONTA + "registrations":
            return self.comprar_cf(corpo)
        if "/dns_records" in caminho:
            if metodo == "GET":
                return 200, {"result": [r for r in self.dns if caminho.endswith("?name=" + r["name"])]}
            if self.opcoes.get("dns_estranho"):
                return 200, b"<html>"
            registro = dict(corpo, id=corpo["name"])
            self.dns = [r for r in self.dns if r["id"] != registro["id"]] + [registro]
            return 200, {"success": True, "result": registro}
        if caminho == CONTA + "domain-check" and sum(c[1] == caminho for c in self.chamadas) > 1:
            self.opcoes["cloudflare"] = self.opcoes.get("cloudflare_depois", self.opcoes["cloudflare"])
        nosso = "cloudflare" in self.nossos
        item = {"name": D, "registrable": self.opcoes["livre"], "reason": "domain_unavailable", "pricing": {"currency": "USD", "registration_cost": self.opcoes["cloudflare"], "renewal_cost": "9.00"}}
        fixas = {
            "/cf/zones?per_page=1": [{"account": {"id": "c1"}}],
            "/cf/zones?name=" + D: [{"id": "z1"}] if nosso else [],
            CONTA + "domain-check": {"domains": [item]},
            CONTA + "registrations/" + D + "/registration-status": {"state": self.opcoes["estado_cf"]},
        }
        if caminho == CONTA + "registrations/" + D:
            return (200, {"result": {"auto_renew": self.opcoes.get("renova_cf", False)}}) if nosso else (404, {"result": None})
        return 200, {"result": fixas[caminho]}

    def comprar_cf(self, corpo):
        codigo = self.opcoes["resposta_cf"]
        if codigo in (201, 202):
            self.nossos.add("cloudflare")
        return codigo, {"result": {"state": "in_progress" if codigo == 202 else self.opcoes["estado_cf"]}, "errors": [{"message": "motivo do fornecedor"}]}


class Porta(BaseHTTPRequestHandler):
    def atender(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(tamanho)) if tamanho else None
        loja = self.server.loja
        with self.server.vez:
            loja.chamadas.append((self.command, self.path, corpo))
            codigo, resposta = loja.responder(self.command, self.path, corpo)
        bruto = resposta if isinstance(resposta, bytes) else json.dumps(resposta).encode()
        self.send_response(codigo)
        self.send_header("Content-Length", str(len(bruto)))
        self.end_headers()
        self.wfile.write(bruto)

    do_GET = do_POST = do_PUT = do_DELETE = atender

    def log_message(self, *_):
        pass


def abrir(loja):
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Porta)
    servidor.loja, servidor.vez = loja, threading.Lock()
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor, "http://127.0.0.1:%d" % servidor.server_port
