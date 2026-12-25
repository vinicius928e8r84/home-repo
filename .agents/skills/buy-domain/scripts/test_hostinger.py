import contextlib, importlib.util, json, os, stat, subprocess, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).with_name("hostinger.py")
PRECO = {"id": "hostingercom-domain-shop-usd-1y", "currency": "USD", "price": 2499, "first_period_price": 199, "period": 1, "period_unit": "year"}


class Estado:
    def __init__(self, **opcoes):
        self.opcoes, self.chamadas, self.portfolio = opcoes, [], []
        self.zona = [{"name": "@", "type": "MX", "records": [{"content": "mx.mail."}]}, *opcoes.get("zona", [])]
        self.privacidade, self.renovacao = False, True


COMPRA = "/api/domains/v1/portfolio"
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
    def responder(self, codigo, corpo):
        bruto = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
        self.send_response(codigo)
        if codigo == 302:
            self.send_header("Location", self.server.estado.opcoes["desvio"])
        self.send_header("Content-Length", str(len(bruto) + self.server.estado.opcoes.get("falta", 0) * (self.path == COMPRA and self.command == "POST")))
        self.end_headers()
        self.wfile.write(bruto)

    def tratar(self, metodo):
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(tamanho)) if tamanho else None
        self.server.estado.chamadas.append((metodo, self.path, corpo))
        rota = ROTAS.get((metodo, self.path))
        codigo, resposta = getattr(self, rota)(corpo) if rota else (404, {})
        with contextlib.suppress(ConnectionError):
            self.responder(codigo, resposta)

    def catalogo(self, corpo):
        opcoes = self.server.estado.opcoes
        preco = dict(PRECO, **opcoes.get("preco", {}))
        return 200, [*opcoes.get("outros_itens", []), {"id": "d", "name": ".shop domain", "category": "DOMAIN", "prices": [preco]}]

    def cartoes(self, corpo):
        return 200, self.server.estado.opcoes.get("cartoes", [{"id": 1, "is_expired": False, "is_suspended": False}])

    def whois(self, corpo):
        opcoes = self.server.estado.opcoes
        if opcoes.get("juntas"):
            opcoes["juntas"].wait(20)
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
        if estado.opcoes.get("demora"):
            threading.Event().wait(2)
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


class Hostinger(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.env = Path(self.pasta.name) / "h.env"
        self.env.write_text("HOSTINGER_API_TOKEN=tok-teste\n")
        self.trava = Path(self.pasta.name) / "hostinger-purchases" / "ex.shop.json"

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

    def ambiente(self):
        return dict(os.environ, HOSTINGER_ENV=str(self.env), HOSTINGER_TIMEOUT="1", HOSTINGER_API_BASE="http://127.0.0.1:%d" % self.servidor.server_port)

    def executar(self, *args):
        feito = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, env=self.ambiente(), timeout=60)
        self.erros = feito.stderr
        return feito.returncode, feito.stdout

    def compras(self):
        return [c for c in self.estado.chamadas if c[:2] == ("POST", "/api/domains/v1/portfolio")]

    def desligadas(self):
        return [c[1].split("/")[5] for c in self.estado.chamadas if c[0] == "DELETE"]

    def conta_com(self, nome, **opcoes):
        estado = Estado(outras_assinaturas=[{"id": "outra", "name": nome, "is_auto_renewed": True}], **opcoes)
        estado.portfolio.append({"domain": "ex.shop"})
        return estado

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
        codigo, saida = self.rodar(*COMPRAR)
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(len(self.compras()), 1)
        self.assertEqual(self.compras()[0][2], {"domain": "ex.shop", "item_id": PRECO["id"]})
        self.assertIn("privacy: True", saida)
        self.assertIn("auto-renewal: False", saida)

    def test_dominio_ja_no_portfolio_nao_compra_de_novo(self):
        self.rodar(*COMPRAR)
        codigo, saida = self.executar(*COMPRAR)
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(len(self.compras()), 1)

    def test_resposta_202_para_e_manda_consultar(self):
        codigo, saida = self.rodar(*COMPRAR, compra=(202, {"id": 1, "subscription_id": "sub1", "status": "payment_initiated"}))
        self.assertEqual(codigo, 7)
        self.assertIn("NEVER repeat", saida)
        self.assertEqual(len(self.compras()), 1)

    def test_tempo_esgotado_depois_do_envio_para(self):
        codigo, saida = self.rodar(*COMPRAR, demora=True)
        self.assertEqual(codigo, 7)
        self.assertIn("NEVER repeat", saida)

    def test_sem_cartao_ou_sem_whois_diz_qual_falta_e_nao_compra(self):
        codigo, saida = self.rodar(*COMPRAR, cartoes=[])
        self.assertEqual((codigo, self.compras()), (8, []))
        self.assertIn("payment method", saida)
        codigo, saida = self.rodar(*COMPRAR, whois=[])
        self.assertEqual((codigo, self.compras()), (8, []))
        self.assertIn("WHOIS", saida)

    def test_privacidade_que_nao_ligou_falha_alto(self):
        codigo, saida = self.rodar(*COMPRAR, sem_privacidade=True)
        self.assertEqual(codigo, 7, saida)
        self.assertIn("privacy must be on", saida)

    def test_indisponivel_nao_compra(self):
        codigo, _ = self.rodar(*COMPRAR, livre=False)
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

    def test_nome_que_nao_e_dominio_para_antes_de_qualquer_chamada(self):
        for comando in (["buy"], ["status"], ["dns"]):
            for nome in ("../../billing/v1/x.shop", "ex.shop/..", "shop", "-ex.shop"):
                with self.subTest(comando=comando, nome=nome):
                    codigo, saida = self.rodar(*comando, nome, *["203.0.113.7"] * (comando == ["dns"]))
                    self.assertEqual((codigo, self.estado.chamadas), (2, []), saida + self.erros)
                    self.assertIn("not a valid domain name", saida)

    def test_rodar_de_novo_sem_resposta_certa_nao_compra_outra_vez(self):
        pendente = (202, {"id": 1, "subscription_id": "sub1", "status": "payment_initiated"})
        casos = {"202": {"compra": pendente}, "tempo esgotado": {"demora": True, "portfolio_atrasado": True}, "500": {"compra": (500, {})}, "403": {"compra": (403, {})},
                 "200 e portfolio atrasado": {"portfolio_atrasado": True}}
        for nome, opcoes in casos.items():
            with self.subTest(nome):
                self.trava.unlink(missing_ok=True)
                self.assertEqual(self.rodar(*COMPRAR, **opcoes)[0], 7, self.erros)
                codigo, saida = self.executar(*COMPRAR)
                self.assertEqual(len(self.compras()), 1, saida)
                self.assertEqual(codigo, 9, saida + self.erros)
                for trecho in ("hPanel", "hostinger.py status ex.shop", str(self.trava)):
                    self.assertIn(trecho, saida)

    def test_duas_execucoes_juntas_enviam_uma_compra(self):
        self.ligar(Estado(juntas=threading.Barrier(2)))
        comando = [sys.executable, "-I", str(SCRIPT), *COMPRAR]
        juntas = [subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.ambiente()) for _ in range(2)]
        saidas = [p.communicate(timeout=60)[0].decode() for p in juntas]
        self.assertEqual(len(self.compras()), 1, saidas)
        self.assertEqual(sorted(p.returncode for p in juntas), [0, 9], saidas)

    def test_compra_feita_continua_travada_se_sumir_do_portfolio(self):
        self.assertEqual(self.rodar(*COMPRAR)[0], 0)
        self.estado.portfolio.clear()
        self.assertEqual(self.executar(*COMPRAR)[0], 9)
        self.assertEqual(len(self.compras()), 1)

    def test_apagar_a_intencao_a_mao_libera(self):
        self.rodar(*COMPRAR, compra=(500, {}))
        self.trava.unlink()
        del self.estado.opcoes["compra"]
        codigo, saida = self.executar(*COMPRAR)
        self.assertEqual((codigo, len(self.compras())), (0, 2), saida)

    def test_recusa_certa_apaga_a_intencao(self):
        for recusa in (401, 422):
            with self.subTest(recusa):
                codigo, saida = self.rodar(*COMPRAR, compra=(recusa, {}))
                self.assertEqual((codigo, self.trava.exists()), (7, False), saida)
                self.assertIn("nothing was bought", saida)
                self.assertEqual(len(self.compras()), 1)

    def test_conexao_recusada_apaga_a_intencao(self):
        codigo, saida = self.rodar(*COMPRAR, some_antes_da_compra=True)
        self.assertEqual((codigo, self.compras(), self.trava.exists()), (7, [], False), saida + self.erros)
        self.assertIn("nothing was bought", saida)

    def test_intencao_esta_no_disco_antes_do_envio(self):
        vistas = []
        codigo, saida = self.rodar(*COMPRAR, ao_comprar=lambda: vistas.append(json.loads(self.trava.read_text())))
        self.assertEqual(codigo, 0, saida + self.erros)
        self.assertEqual([(v["domain"], v["item_id"]) for v in vistas], [("ex.shop", PRECO["id"])])

    def test_sem_conseguir_gravar_a_intencao_nao_compra(self):
        self.trava.parent.write_text("")
        codigo, saida = self.rodar(*COMPRAR)
        self.assertEqual((codigo, self.compras()), (7, []), saida + self.erros)
        self.assertIn("nothing was sent", saida)

    def test_intencao_sincroniza_o_arquivo_e_a_pasta(self):
        with mock.patch.dict(os.environ, HOSTINGER_ENV=str(self.env)):
            spec = importlib.util.spec_from_file_location("hostinger_em_teste", SCRIPT)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
        gravados = []
        with mock.patch.object(modulo.os, "fsync", lambda fd: gravados.append((stat.S_ISDIR(os.fstat(fd).st_mode), os.fstat(fd).st_ino, os.fstat(fd).st_size > 0))):
            modulo.travar("ex.shop", PRECO)
        self.assertIn((False, self.trava.stat().st_ino, True), gravados)
        self.assertIn(self.trava.parent.stat().st_ino, [ino for pasta, ino, _ in gravados if pasta])
        self.assertEqual(stat.S_IMODE(self.trava.stat().st_mode), 0o600)

    def test_resposta_cortada_ou_que_nao_e_json_trava_sem_traceback(self):
        inteira = json.dumps({"id": 1, "subscription_id": "sub1", "status": "completed"}).encode()
        casos = {"cortada": {"compra": (200, inteira[:20]), "falta": 40}, "html": {"compra": (200, b"<html>ok</html>")}, "fora do utf-8": {"compra": (200, b"\xff\xfe\x00")},
                 "vazia": {"compra": (200, b"")}, "lista": {"compra": (200, [1])}, "texto": {"compra": (200, "ok")}}
        for nome, opcoes in casos.items():
            with self.subTest(nome):
                self.trava.unlink(missing_ok=True)
                codigo, saida = self.rodar(*COMPRAR, **opcoes)
                self.assertNotIn("Traceback", self.erros)
                self.assertEqual(codigo, 7, saida)
                self.assertIn("NEVER repeat", saida)
                self.assertEqual((self.executar(*COMPRAR)[0], len(self.compras())), (9, 1))

    def test_pedido_que_nao_terminou_nao_e_compra_feita(self):
        for situacao in ("failed", "cancelled", "awaiting_payment", "refunded", "fraud_refund", "pending", "processing", "payment_initiated", None):
            with self.subTest(situacao):
                self.trava.unlink(missing_ok=True)
                codigo, saida = self.rodar(*COMPRAR, situacao=situacao, portfolio_atrasado=True)
                self.assertEqual(codigo, 7, saida)
                self.assertIn("order status is %s, not completed" % situacao, saida)
                self.assertNotIn("ordered", saida)
                self.assertEqual((self.executar(*COMPRAR)[0], len(self.compras())), (9, 1))

    def test_status_desliga_so_a_assinatura_de_nome_inteiro_igual(self):
        codigo, saida = self.rodar("status", "ex.shop", estado=self.conta_com("flex.shop"))
        self.assertEqual((codigo, self.desligadas()), (0, ["sub1"]), saida)
        self.assertTrue(self.estado.opcoes["outras_assinaturas"][0]["is_auto_renewed"])

    def test_depois_da_compra_le_de_volta_a_assinatura_do_pedido(self):
        flex = [{"id": "outra", "name": "flex.shop", "is_auto_renewed": False}]
        codigo, saida = self.rodar(*COMPRAR, outras_assinaturas=flex, renovacao_teimosa=True)
        self.assertEqual((codigo, self.desligadas()), (7, ["sub1"]), saida)
        self.assertIn("auto-renewal: True", saida)

    def test_nome_de_produto_usa_o_id_do_pedido_tambem_no_status(self):
        self.assertEqual(self.rodar(*COMPRAR, nome_da_assinatura=".SHOP Domain")[0], 0)
        self.estado.renovacao = True
        codigo, saida = self.executar("status", "ex.shop")
        self.assertEqual((codigo, self.desligadas()), (0, ["sub1", "sub1"]), saida)
        self.assertIn("auto-renewal: False", saida)

    def test_id_do_pedido_202_fica_guardado(self):
        pendente = (202, {"id": 1, "subscription_id": "sub1", "status": "payment_initiated"})
        self.assertEqual(self.rodar(*COMPRAR, compra=pendente, nome_da_assinatura=".SHOP Domain")[0], 7)
        self.estado.portfolio.append({"domain": "ex.shop"})
        codigo, saida = self.executar(*COMPRAR)
        self.assertEqual((codigo, self.desligadas(), len(self.compras())), (0, ["sub1"], 1), saida)

    def test_sem_id_e_sem_um_nome_igual_avisa_e_nao_mexe_em_nenhuma(self):
        casos = {"nome de produto": (".SHOP Domain", ".SHOP Domain"), "so parecidas": ("flex.shop", "ex.shopping"), "duas iguais": ("ex.shop", "ex.shop")}
        for nome, (outra, dela) in casos.items():
            with self.subTest(nome):
                codigo, saida = self.rodar("status", "ex.shop", estado=self.conta_com(outra, nome_da_assinatura=dela))
                self.assertEqual((codigo, self.desligadas()), (7, []), saida)
                self.assertIn("no subscription was changed", saida)
                self.assertIn("privacy: True", saida)

    def test_compra_sem_id_no_pedido_e_com_nome_de_produto_avisa(self):
        codigo, saida = self.rodar(*COMPRAR, sem_id=True, nome_da_assinatura=".SHOP Domain")
        self.assertEqual((codigo, self.desligadas()), (7, []), saida)
        self.assertIn("no subscription was changed", saida)


if __name__ == "__main__":
    unittest.main()
