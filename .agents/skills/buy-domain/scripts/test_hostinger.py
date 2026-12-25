import json, os, subprocess, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCRIPT = Path(__file__).with_name("hostinger.py")
PRECO = {"id": "hostingercom-domain-shop-usd-1y", "currency": "USD", "price": 2499, "first_period_price": 199, "period": 1, "period_unit": "year"}


class Estado:
    def __init__(self, **opcoes):
        self.opcoes, self.chamadas, self.portfolio, self.zona = opcoes, [], [], [{"name": "@", "type": "MX", "records": [{"content": "mx.mail."}]}]
        self.privacidade, self.renovacao = False, True


ROTAS = {
    ("GET", "/api/billing/v1/catalog"): "catalogo",
    ("GET", "/api/billing/v1/payment-methods"): "cartoes",
    ("GET", "/api/domains/v1/whois"): "whois",
    ("POST", "/api/domains/v1/availability"): "disponibilidade",
    ("GET", "/api/domains/v1/portfolio"): "lista",
    ("POST", "/api/domains/v1/portfolio"): "compra",
    ("DELETE", "/api/billing/v1/subscriptions/sub1/auto-renewal/disable"): "sem_renovacao",
    ("PUT", "/api/domains/v1/portfolio/ex.shop/privacy-protection"): "privacidade",
    ("GET", "/api/domains/v1/portfolio/ex.shop"): "ficha",
    ("GET", "/api/billing/v1/subscriptions"): "assinaturas",
    ("PUT", "/api/dns/v1/zones/ex.shop"): "gravar_zona",
    ("GET", "/api/dns/v1/zones/ex.shop"): "ler_zona",
}


class Falso(BaseHTTPRequestHandler):
    def responder(self, codigo, corpo):
        self.send_response(codigo)
        self.end_headers()
        self.wfile.write(json.dumps(corpo).encode())

    def tratar(self, metodo):
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(tamanho)) if tamanho else None
        self.server.estado.chamadas.append((metodo, self.path, corpo))
        rota = ROTAS.get((metodo, self.path))
        codigo, resposta = getattr(self, rota)(corpo) if rota else (404, {})
        self.responder(codigo, resposta)

    def catalogo(self, corpo):
        return 200, [{"id": "d", "name": ".shop domain", "category": "DOMAIN", "prices": [PRECO]}]

    def cartoes(self, corpo):
        return 200, self.server.estado.opcoes.get("cartoes", [{"id": 1, "is_expired": False, "is_suspended": False}])

    def whois(self, corpo):
        return 200, self.server.estado.opcoes.get("whois", [{"id": 5, "tld": "shop"}])

    def disponibilidade(self, corpo):
        return 200, [{"domain": "ex.shop", "is_available": self.server.estado.opcoes.get("livre", True), "is_premium": False}]

    def lista(self, corpo):
        return 200, self.server.estado.portfolio

    def compra(self, corpo):
        estado = self.server.estado
        if estado.opcoes.get("demora"):
            threading.Event().wait(3)
        if estado.opcoes.get("aceito"):
            return 202, {"id": 1, "subscription_id": "sub1", "status": "pending"}
        estado.portfolio.append({"domain": corpo["domain"]})
        return 200, {"id": 1, "subscription_id": "sub1", "status": "completed"}

    def sem_renovacao(self, corpo):
        self.server.estado.renovacao = False
        return 200, {}

    def privacidade(self, corpo):
        self.server.estado.privacidade = not self.server.estado.opcoes.get("sem_privacidade")
        return 200, {}

    def ficha(self, corpo):
        return 200, {"domain": "ex.shop", "is_privacy_protected": self.server.estado.privacidade}

    def assinaturas(self, corpo):
        return 200, [{"id": "sub1", "name": "ex.shop", "is_auto_renewed": self.server.estado.renovacao}]

    def gravar_zona(self, corpo):
        estado = self.server.estado
        estado.zona = [z for z in estado.zona if not (z["type"] == "A" and z["name"] in ("@", "www"))]
        estado.zona += [{"name": z["name"], "type": z["type"], "records": z["records"]} for z in corpo["zone"]]
        return 200, {"message": "ok"}

    def ler_zona(self, corpo):
        return 200, self.server.estado.zona

    def do_GET(self):
        self.tratar("GET")

    def do_POST(self):
        self.tratar("POST")

    def do_PUT(self):
        self.tratar("PUT")

    def do_DELETE(self):
        self.tratar("DELETE")

    def log_message(self, *args):
        pass


class Hostinger(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.env = Path(self.pasta.name) / "h.env"
        self.env.write_text("HOSTINGER_API_TOKEN=tok-teste\n")

    def tearDown(self):
        self.servidor.shutdown()
        self.pasta.cleanup()

    def rodar(self, *args, estado=None, **opcoes):
        self.estado = estado or Estado(**opcoes)
        self.servidor = HTTPServer(("127.0.0.1", 0), Falso)
        self.servidor.estado = self.estado
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        ambiente = dict(os.environ, HOSTINGER_ENV=str(self.env), HOSTINGER_TIMEOUT="1", HOSTINGER_API_BASE="http://127.0.0.1:%d" % self.servidor.server_port)
        feito = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, env=ambiente, timeout=60)
        return feito.returncode, feito.stdout

    def compras(self):
        return [c for c in self.estado.chamadas if c[:2] == ("POST", "/api/domains/v1/portfolio")]

    def test_primeira_rodada_so_mostra_o_preco(self):
        codigo, saida = self.rodar("buy", "ex.shop")
        self.assertEqual(codigo, 4, saida)
        self.assertIn("USD 1.99 first year, USD 24.99 per year", saida)
        self.assertEqual(self.compras(), [])

    def test_preco_diferente_recusa(self):
        codigo, _ = self.rodar("buy", "ex.shop", "--confirm-price", "0.99")
        self.assertEqual(codigo, 4)
        self.assertEqual(self.compras(), [])

    def test_compra_confirmada_liga_privacidade_desliga_renovacao_e_le_de_volta(self):
        codigo, saida = self.rodar("buy", "ex.shop", "--confirm-price", "1.99")
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(len(self.compras()), 1)
        self.assertEqual(self.compras()[0][2], {"domain": "ex.shop", "item_id": PRECO["id"]})
        self.assertIn("privacy: True", saida)
        self.assertIn("auto-renewal: False", saida)

    def test_dominio_ja_no_portfolio_nao_compra_de_novo(self):
        self.rodar("buy", "ex.shop", "--confirm-price", "1.99")
        self.servidor.shutdown()
        codigo, saida = self.rodar("buy", "ex.shop", "--confirm-price", "1.99", estado=self.estado)
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(len(self.compras()), 1)

    def test_resposta_202_para_e_manda_consultar(self):
        codigo, saida = self.rodar("buy", "ex.shop", "--confirm-price", "1.99", aceito=True)
        self.assertEqual(codigo, 7)
        self.assertIn("NEVER repeat", saida)
        self.assertEqual(len(self.compras()), 1)

    def test_tempo_esgotado_depois_do_envio_para(self):
        codigo, saida = self.rodar("buy", "ex.shop", "--confirm-price", "1.99", demora=True)
        self.assertEqual(codigo, 7)
        self.assertIn("NEVER repeat", saida)

    def test_sem_cartao_ou_sem_whois_diz_qual_falta_e_nao_compra(self):
        codigo, saida = self.rodar("buy", "ex.shop", "--confirm-price", "1.99", cartoes=[])
        self.assertEqual((codigo, self.compras()), (8, []))
        self.assertIn("payment method", saida)
        codigo, saida = self.rodar("buy", "ex.shop", "--confirm-price", "1.99", whois=[])
        self.assertEqual((codigo, self.compras()), (8, []))
        self.assertIn("WHOIS", saida)

    def test_privacidade_que_nao_ligou_falha_alto(self):
        codigo, saida = self.rodar("buy", "ex.shop", "--confirm-price", "1.99", sem_privacidade=True)
        self.assertEqual(codigo, 7, saida)
        self.assertIn("privacy must be on", saida)

    def test_indisponivel_nao_compra(self):
        codigo, _ = self.rodar("buy", "ex.shop", "--confirm-price", "1.99", livre=False)
        self.assertEqual((codigo, self.compras()), (2, []))

    def test_dns_poe_o_ip_em_arroba_e_www_e_guarda_o_email(self):
        codigo, saida = self.rodar("dns", "ex.shop", "203.0.113.7")
        self.assertEqual(codigo, 0, saida)
        zona = {(z["name"], z["type"]): [r["content"] for r in z["records"]] for z in self.estado.zona}
        self.assertEqual(zona[("@", "A")], ["203.0.113.7"])
        self.assertEqual(zona[("www", "A")], ["203.0.113.7"])
        self.assertEqual(zona[("@", "MX")], ["mx.mail."])
        corpo = [c for c in self.estado.chamadas if c[0] == "PUT"][0][2]
        self.assertEqual({z["type"] for z in corpo["zone"]}, {"A"})


if __name__ == "__main__":
    unittest.main()
