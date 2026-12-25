import contextlib, json, os, subprocess, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPT = Path(__file__).with_name("hostinger.py")
PRECO = {"id": "hostingercom-domain-shop-usd-1y", "currency": "USD", "price": 2499, "first_period_price": 199, "period": 1, "period_unit": "year"}


class Estado:
    def __init__(self, **opcoes):
        self.opcoes, self.chamadas, self.portfolio = opcoes, [], []
        self.zona = [{"name": "@", "type": "MX", "records": [{"content": "mx.mail."}]}, *opcoes.get("zona", [])]
        self.privacidade, self.renovacao = False, True
        self.presa, self.solta = threading.Event(), threading.Event()


COMPRA = "/api/domains/v1/portfolio"
PRAZO_SO_DA_PRESA = """
import json, runpy, sys, urllib.request
presa, script = json.loads(sys.argv[1]), sys.argv[2]
sys.argv = sys.argv[2:]
abrir = urllib.request.OpenerDirector.open
def open(self, pedido, data=None, timeout=None):
    return abrir(self, pedido, data, 0.3 if [pedido.get_method(), pedido.selector] == presa else timeout)
urllib.request.OpenerDirector.open = open
runpy.run_path(script, run_name="__main__")
"""
COMPRAR = ("buy", "ex.shop", "--confirm-price", "1.99")
ROTAS = {
    ("GET", "/api/billing/v1/catalog"): "catalogo",
    ("GET", "/api/billing/v1/payment-methods"): "cartoes",
    ("GET", "/api/domains/v1/whois"): "whois",
    ("POST", "/api/domains/v1/availability"): "disponibilidade",
    ("GET", "/api/domains/v1/portfolio"): "lista",
    ("POST", "/api/domains/v1/portfolio"): "compra",
    ("DELETE", "/api/billing/v1/subscriptions/sub1/auto-renewal/disable"): "sem_renovacao",
    ("DELETE", "/api/billing/v1/subscriptions/outra/auto-renewal/disable"): "outra_sem_renovacao",
    ("PUT", "/api/domains/v1/portfolio/ex.shop/privacy-protection"): "privacidade",
    ("GET", "/api/domains/v1/portfolio/ex.shop"): "ficha",
    ("GET", "/api/billing/v1/subscriptions"): "assinaturas",
    ("PUT", "/api/dns/v1/zones/ex.shop"): "gravar_zona",
    ("GET", "/api/dns/v1/zones/ex.shop"): "ler_zona",
}


class Falso(BaseHTTPRequestHandler):
    def responder(self, codigo, corpo, falta):
        bruto = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
        self.send_response(codigo)
        if codigo == 302:
            self.send_header("Location", self.server.estado.opcoes["desvio"])
        self.send_header("Content-Length", str(len(bruto) + falta))
        self.end_headers()
        self.wfile.write(bruto)

    def tratar(self, metodo):
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(tamanho)) if tamanho else None
        self.server.estado.chamadas.append((metodo, self.path, corpo))
        rota = ROTAS.get((metodo, self.path))
        codigo, resposta = getattr(self, rota)(corpo) if rota else (404, {})
        if self.server.estado.opcoes.get("desviada") == (metodo, self.path):
            codigo = 302
        falta = self.server.estado.opcoes.get("falta", 0) * ((metodo, self.path) == ("POST", COMPRA))
        estraga, modo = self.server.estado.opcoes.get("estraga", (None, None))
        if estraga == (metodo, self.path):
            codigo, resposta, falta = self.estragar(modo, codigo, resposta)
        with contextlib.suppress(ConnectionError):
            self.responder(codigo, resposta, falta)

    def estragar(self, modo, codigo, resposta):
        if modo == "presa":
            self.server.estado.presa.set()
            self.server.estado.solta.wait(300)
        trocas = {"cortada": (codigo, resposta, 40), "html": (200, b"<html>ok</html>", 0), "vazia": (200, b"", 0), "500": (500, {}, 0)}
        return trocas.get(modo, (codigo, resposta, 0))

    def catalogo(self, corpo):
        opcoes = self.server.estado.opcoes
        preco = dict(PRECO, **opcoes.get("preco", {}))
        return 200, [*opcoes.get("outros_itens", []), {"id": "d", "name": ".shop domain", "category": "DOMAIN", "prices": [preco]}]

    def cartoes(self, corpo):
        return 200, self.server.estado.opcoes.get("cartoes", [{"id": 1, "is_expired": False, "is_suspended": False}])

    def whois(self, corpo):
        opcoes = self.server.estado.opcoes
        if opcoes.get("juntas"):
            opcoes["juntas"].wait(60)
        if opcoes.get("some_antes_da_compra"):
            self.server.shutdown()
            self.server.server_close()
        return 200, opcoes.get("whois", [{"id": 5, "tld": "shop"}])

    def disponibilidade(self, corpo):
        opcoes = self.server.estado.opcoes
        return 200, [{"domain": "ex.shop", "is_available": opcoes.get("livre", True), "is_premium": opcoes.get("premium", False)}]

    def lista(self, corpo):
        return 200, self.server.estado.portfolio

    def compra(self, corpo):
        estado = self.server.estado
        estado.opcoes.get("ao_comprar", lambda: None)()
        pedido = {"id": 1, "subscription_id": None if estado.opcoes.get("sem_id") else "sub1", "status": estado.opcoes.get("situacao", "completed")}
        if "compra" in estado.opcoes:
            return estado.opcoes["compra"]
        if not estado.opcoes.get("portfolio_atrasado"):
            estado.portfolio.append({"domain": corpo["domain"]})
        return 200, pedido

    def sem_renovacao(self, corpo):
        self.server.estado.renovacao = bool(self.server.estado.opcoes.get("renovacao_teimosa"))
        return 200, {}

    def outra_sem_renovacao(self, corpo):
        for assinatura in self.server.estado.opcoes["outras_assinaturas"]:
            assinatura["is_auto_renewed"] = False
        return 200, {}

    def privacidade(self, corpo):
        self.server.estado.privacidade = not self.server.estado.opcoes.get("sem_privacidade")
        return 200, {}

    def ficha(self, corpo):
        estado = self.server.estado
        return (200, {"domain": "ex.shop", "is_privacy_protected": estado.privacidade}) if {"domain": "ex.shop"} in estado.portfolio else (404, {})

    def assinaturas(self, corpo):
        estado = self.server.estado
        return 200, [*estado.opcoes.get("outras_assinaturas", []), {"id": "sub1", "name": estado.opcoes.get("nome_da_assinatura", "ex.shop"), "is_auto_renewed": estado.renovacao}]

    def gravar_zona(self, corpo):
        estado = self.server.estado
        for novo in corpo["zone"]:
            iguais = [z for z in estado.zona if (z["name"], z["type"]) == (novo["name"], novo["type"])]
            antigos = [] if corpo.get("overwrite", True) else [r for z in iguais for r in z["records"]]
            estado.zona = [z for z in estado.zona if z not in iguais] + [{"name": novo["name"], "type": novo["type"], "records": antigos + novo["records"]}]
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


class CasoHostinger(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.env = Path(self.pasta.name) / "h.env"
        self.env.write_text("HOSTINGER_API_TOKEN=tok-teste\n")
        self.trava = Path(self.pasta.name) / "hostinger-purchases" / "ex.shop.json"
        self.estado, self.codigo, self.saida, self.erros = None, None, "", ""

    def tearDown(self):
        self.pasta.cleanup()

    def rodar(self, *args, estado=None, **opcoes):
        self.ligar(estado or Estado(**opcoes))
        return self.executar(*args)

    def ligar(self, estado):
        self.estado = estado
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Falso)
        self.servidor.estado = estado
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.addCleanup(estado.solta.set)

    def ambiente(self):
        sem_prazo = {nome: valor for nome, valor in os.environ.items() if nome != "HOSTINGER_TIMEOUT"}
        return dict(sem_prazo, HOSTINGER_ENV=str(self.env), HOSTINGER_API_BASE="http://127.0.0.1:%d" % self.servidor.server_port)

    def executar(self, *args):
        chamada, modo = self.estado.opcoes.get("estraga", (None, None))
        inicio = ["-c", PRAZO_SO_DA_PRESA, json.dumps(chamada)] if modo == "presa" else []
        feito = subprocess.run([sys.executable, "-I", *inicio, str(SCRIPT), *args], capture_output=True, text=True, env=self.ambiente(), timeout=300)
        self.codigo, self.saida, self.erros = feito.returncode, feito.stdout, feito.stderr
        if modo == "presa":
            self.assertTrue(self.estado.presa.wait(60), "a chamada presa nunca chegou")
        return feito.returncode, feito.stdout

    def _formatMessage(self, msg, padrao):
        rodada = "\nultima rodada: codigo %s, %d POST de compra, trava no disco: %s\nstdout:\n%s\nstderr:\n%s"
        compras = len(self.compras()) if self.estado else 0
        return super()._formatMessage(msg, padrao) + rodada % (self.codigo, compras, self.trava.exists(), self.saida, self.erros)

    def compras(self):
        return [c for c in self.estado.chamadas if c[:2] == ("POST", "/api/domains/v1/portfolio")]

    def desligadas(self):
        return [c[1].split("/")[5] for c in self.estado.chamadas if c[0] == "DELETE"]

    def conta_com(self, nome, **opcoes):
        estado = Estado(outras_assinaturas=[{"id": "outra", "name": nome, "is_auto_renewed": True}], **opcoes)
        estado.portfolio.append({"domain": "ex.shop"})
        return estado
