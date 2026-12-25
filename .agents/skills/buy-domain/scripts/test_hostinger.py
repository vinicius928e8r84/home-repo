import importlib.util, json, os, stat, subprocess, sys, threading, unittest
from http.server import HTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apoio_hostinger import COMPRA, COMPRAR, PRECO, SCRIPT, CasoHostinger, Estado, Falso  # noqa: E402


class Alheio(Falso):
    def tratar(self, metodo):
        self.server.recebidos.append(self.headers.get("Authorization"))


class Compra(CasoHostinger):
    def test_primeira_rodada_so_mostra_o_preco(self):
        codigo, saida = self.rodar("buy", "ex.shop")
        self.assertEqual(codigo, 4, saida)
        self.assertIn("USD 1.99 first year, USD 24.99 per year", saida)
        self.assertEqual(self.compras(), [])

    def test_preco_diferente_recusa(self):
        codigo, _ = self.rodar("buy", "ex.shop", "--confirm-price", "0.99")
        self.assertEqual(codigo, 4)
        self.assertEqual(self.compras(), [])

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
        codigo, saida = self.rodar(*COMPRAR, estraga=(("POST", COMPRA), "presa"))
        self.assertEqual((codigo, len(self.compras())), (11, 1))
        self.assertIn("NEVER repeat", saida)

    def test_sem_cartao_ou_sem_whois_diz_qual_falta_e_nao_compra(self):
        codigo, saida = self.rodar(*COMPRAR, cartoes=[])
        self.assertEqual((codigo, self.compras()), (8, []))
        self.assertIn("payment method", saida)
        codigo, saida = self.rodar(*COMPRAR, whois=[])
        self.assertEqual((codigo, self.compras()), (8, []))
        self.assertIn("WHOIS", saida)

    def test_indisponivel_nao_compra(self):
        codigo, _ = self.rodar(*COMPRAR, livre=False)
        self.assertEqual((codigo, self.compras()), (2, []))

    def test_nome_que_nao_e_dominio_para_antes_de_qualquer_chamada(self):
        for comando in (["buy"], ["status"], ["dns"]):
            for nome in ("../../billing/v1/x.shop", "ex.shop/..", "shop", "-ex.shop"):
                with self.subTest(comando=comando, nome=nome):
                    codigo, saida = self.rodar(*comando, nome, *["203.0.113.7"] * (comando == ["dns"]))
                    self.assertEqual((codigo, self.estado.chamadas), (2, []), saida + self.erros)
                    self.assertIn("not a valid domain name", saida)

    def test_rodar_de_novo_sem_resposta_certa_nao_compra_outra_vez(self):
        pendente = (202, {"id": 1, "subscription_id": "sub1", "status": "payment_initiated"})
        casos = {"202": {"compra": pendente}, "500": {"compra": (500, {})}, "403": {"compra": (403, {})},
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

    def importar(self):
        with mock.patch.dict(os.environ, HOSTINGER_ENV=str(self.env)):
            spec = importlib.util.spec_from_file_location("hostinger_em_teste", SCRIPT)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
        return modulo

    def test_disco_que_falha_ao_gravar_a_intencao_nao_deixa_trava(self):
        modulo = self.importar()
        real, chamadas = os.fsync, []

        def falha_na(vez):
            def fsync(fd):
                chamadas.append(fd)
                if len(chamadas) == vez:
                    raise OSError("disco cheio")
                real(fd)
            return fsync

        for vez in (1, 2, 3):
            chamadas.clear()
            with self.subTest(vez), mock.patch.object(modulo.os, "fsync", falha_na(vez)), self.assertRaises(modulo.Parada) as parada:
                modulo.travar("ex.shop", PRECO)
            self.assertIn("nothing was sent", str(parada.exception))
            self.assertFalse(self.trava.exists())

    def test_intencao_sincroniza_o_arquivo_e_a_pasta(self):
        modulo = self.importar()
        gravados = []
        with mock.patch.object(modulo.os, "fsync", lambda fd: gravados.append((stat.S_ISDIR(os.fstat(fd).st_mode), os.fstat(fd).st_ino, os.fstat(fd).st_size > 0))):
            modulo.travar("ex.shop", PRECO)
        self.assertIn((False, self.trava.stat().st_ino, True), gravados)
        self.assertIn(self.trava.parent.stat().st_ino, [ino for pasta, ino, _ in gravados if pasta])
        self.assertEqual(stat.S_IMODE(self.trava.stat().st_mode), 0o600)

    def test_resposta_cortada_ou_que_nao_e_json_trava_sem_traceback(self):
        inteira = json.dumps({"id": 1, "subscription_id": "sub1", "status": "completed"}).encode()
        casos = {"cortada": (11, {"compra": (200, inteira[:20]), "falta": 40}), "html": (11, {"compra": (200, b"<html>ok</html>")}), "fora do utf-8": (11, {"compra": (200, b"\xff\xfe\x00")}),
                 "vazia": (7, {"compra": (200, b"")}), "lista": (7, {"compra": (200, [1])}), "texto": (7, {"compra": (200, "ok")})}
        for nome, (esperado, opcoes) in casos.items():
            with self.subTest(nome):
                self.trava.unlink(missing_ok=True)
                codigo, saida = self.rodar(*COMPRAR, **opcoes)
                self.assertNotIn("Traceback", self.erros)
                self.assertEqual(codigo, esperado, saida)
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

    def test_shop_nao_casa_com_shopping_nem_com_sufixo_composto(self):
        outros = [{"id": n, "name": n + " domain", "category": "DOMAIN", "prices": [dict(PRECO, id=n, first_period_price=999)]} for n in (".shopping", ".shop.br", ".com.shop")]
        codigo, saida = self.rodar(*COMPRAR, outros_itens=outros)
        self.assertEqual(codigo, 0, saida)
        self.assertEqual([c[2]["item_id"] for c in self.compras()], [PRECO["id"]])

    def test_token_nao_segue_desvio_para_outro_servidor(self):
        for metodo, caminho, esperado in (("GET", "/api/billing/v1/catalog", 0), ("POST", COMPRA, 1)):
            with self.subTest(metodo):
                alheio = HTTPServer(("127.0.0.1", 0), Alheio)
                alheio.recebidos = []
                threading.Thread(target=alheio.serve_forever, daemon=True).start()
                codigo, saida = self.rodar(*COMPRAR, desviada=(metodo, caminho), desvio="http://127.0.0.1:%d/" % alheio.server_port)
                alheio.shutdown()
                alheio.server_close()
                self.assertEqual((alheio.recebidos, codigo, len(self.compras())), ([], 7, esperado), saida)
                self.assertIn("answered 302", saida)

    def test_confirmacao_mostra_a_moeda(self):
        codigo, saida = self.rodar("buy", "ex.shop", preco={"currency": "BRL"})
        self.assertEqual(codigo, 4)
        parada = saida.partition("STOP 4")[2]
        self.assertIn("BRL 1.99", parada)
        self.assertIn("BRL 24.99", parada)
        codigo, saida = self.executar(*COMPRAR)
        self.assertEqual(codigo, 0)
        self.assertIn("ordered ex.shop for BRL 1.99", saida)

    def test_preco_malformado_no_catalogo_recusa_sem_traceback(self):
        ruins = [{campo: valor} for campo in ("first_period_price", "price") for valor in (None, "abc", "199", 1.99, -1, True, [])]
        for preco in [*ruins, {"currency": None}, {"currency": ""}, {"id": None}]:
            with self.subTest(preco):
                self.trava.unlink(missing_ok=True)
                codigo, saida = self.rodar(*COMPRAR, preco=preco)
                self.assertNotIn("Traceback", self.erros)
                self.assertEqual((codigo, self.compras()), (7, []), saida)
                self.assertIn("malformed price", saida)

    def test_preco_confirmado_que_nao_e_numero_recusa_sem_traceback(self):
        for confirmado in ("abc", "1,99", "sNaN", "NaN", "", "USD 1.99"):
            with self.subTest(confirmado):
                codigo, saida = self.rodar("buy", "ex.shop", "--confirm-price", confirmado)
                self.assertNotIn("Traceback", self.erros)
                self.assertEqual((codigo, self.compras()), (4, []), saida)

    def test_preco_confirmado_maior_que_o_do_catalogo_tambem_recusa(self):
        codigo, _ = self.rodar("buy", "ex.shop", "--confirm-price", "2.99")
        self.assertEqual((codigo, self.compras()), (4, []))

    def test_dominio_premium_nao_compra(self):
        codigo, _ = self.rodar(*COMPRAR, premium=True)
        self.assertEqual((codigo, self.compras()), (2, []))

    def test_cartao_vencido_ou_suspenso_nao_serve(self):
        for vencido, suspenso in ((True, False), (False, True)):
            with self.subTest(vencido=vencido, suspenso=suspenso):
                codigo, saida = self.rodar(*COMPRAR, cartoes=[{"id": 1, "is_expired": vencido, "is_suspended": suspenso}])
                self.assertEqual((codigo, self.compras()), (8, []), saida)


if __name__ == "__main__":
    unittest.main()
