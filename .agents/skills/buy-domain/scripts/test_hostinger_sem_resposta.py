import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apoio_hostinger import COMPRA, COMPRAR, CasoHostinger  # noqa: E402

ANTES = [("GET", COMPRA), ("POST", "/api/domains/v1/availability"), ("GET", "/api/billing/v1/catalog"), ("GET", "/api/billing/v1/payment-methods"), ("GET", "/api/domains/v1/whois")]
DEPOIS = [("DELETE", "/api/billing/v1/subscriptions/sub1/auto-renewal/disable"), ("PUT", COMPRA + "/ex.shop/privacy-protection"), ("GET", COMPRA + "/ex.shop"), ("GET", "/api/billing/v1/subscriptions")]
ILEGIVEIS = ("presa", "cortada", "html")
STATUS = "hostinger.py status ex.shop"


class SemResposta(CasoHostinger):
    def estragadas(self, chamadas, modos, conferir):
        for chamada in chamadas:
            for modo in modos:
                with self.subTest(chamada=chamada, modo=modo):
                    self.trava.unlink(missing_ok=True)
                    self.rodar(*COMPRAR, estraga=(chamada, modo))
                    self.assertEqual(self.erros, "")
                    del self.estado.opcoes["estraga"]
                    conferir(modo)

    def conferir(self, codigo, *trechos):
        self.assertEqual(self.codigo, codigo)
        for trecho in trechos:
            self.assertIn(trecho, self.saida)

    def test_antes_do_envio_diz_que_nada_saiu_e_da_para_rodar_de_novo(self):
        def conferir(modo):
            self.conferir(7 if modo == "500" else 11, "PURCHASE: NOT SENT", "run buy again")
            self.assertEqual((self.compras(), self.trava.exists()), ([], False))
            self.executar(*COMPRAR)
            self.assertEqual((self.codigo, len(self.compras())), (0, 1))

        self.estragadas(ANTES, (*ILEGIVEIS, "500"), conferir)

    def test_no_envio_diz_que_nao_sabe_e_nunca_repete(self):
        def conferir(modo):
            self.conferir(7 if modo == "500" else 11, "PURCHASE: UNKNOWN", "I do not know if ex.shop was bought", "NEVER repeat", "hPanel", STATUS)
            self.assertEqual((len(self.compras()), self.trava.exists()), (1, True))
            self.estado.portfolio.clear()
            self.executar(*COMPRAR)
            self.assertEqual((self.codigo, len(self.compras())), (9, 1))

        self.estragadas([("POST", COMPRA)], (*ILEGIVEIS, "500"), conferir)

    def test_depois_do_envio_diz_que_esta_comprado_e_o_status_termina(self):
        def conferir(modo):
            if self.codigo or modo != "500":
                self.conferir(7 if modo == "500" else 11, "ordered ex.shop", "PURCHASE: BOUGHT", "do not buy it again", STATUS)
            self.assertEqual(len(self.compras()), 1)
            self.executar("status", "ex.shop")
            self.assertEqual((self.codigo, len(self.compras())), (0, 1))

        self.estragadas(DEPOIS, (*ILEGIVEIS, "500"), conferir)

    def test_rodar_de_novo_com_leitura_lenta_ainda_fala_da_compra_incerta(self):
        self.rodar(*COMPRAR, compra=(500, {}))
        self.estado.opcoes["estraga"] = (("GET", COMPRA), "presa")
        for comando in (COMPRAR, ("status", "ex.shop")):
            with self.subTest(comando):
                self.executar(*comando)
                self.assertEqual(self.erros, "")
                self.conferir(11, "PURCHASE: UNKNOWN", "NEVER repeat")
                self.assertEqual(len(self.compras()), 1)

    def test_status_fora_do_portfolio_diz_o_que_sabe_da_compra(self):
        self.rodar("status", "ex.shop")
        self.conferir(7, "not in the portfolio", "PURCHASE: NOT SENT")
        self.rodar(*COMPRAR, compra=(500, {}))
        self.executar("status", "ex.shop")
        self.conferir(9, "not in the portfolio", "PURCHASE: UNKNOWN")
        self.assertEqual((len(self.compras()), self.desligadas()), (1, []))

    def test_json_de_forma_inesperada_nao_vira_traceback(self):
        def conferir(modo):
            self.conferir(11, "PURCHASE: NOT SENT")
            self.assertEqual((modo, self.compras()), ("vazia", []))

        self.estragadas([ANTES[0], ANTES[2], ANTES[3], ANTES[4]], ("vazia",), conferir)

    def test_dns_e_status_sem_resposta_nao_viram_traceback(self):
        zona = "/api/dns/v1/zones/ex.shop"
        casos = [(("dns", "ex.shop", "203.0.113.7"), ("GET", zona)), (("dns", "ex.shop", "203.0.113.7"), ("PUT", zona)), (("status", "ex.shop"), ("GET", COMPRA))]
        for comando, chamada in casos:
            for modo in ILEGIVEIS:
                with self.subTest(chamada=chamada, modo=modo):
                    self.rodar(*comando, estraga=(chamada, modo))
                    self.assertEqual(self.erros, "")
                    self.conferir(11, "run: hostinger.py %s ex.shop" % comando[0])

    def test_sem_o_arquivo_do_token_diz_o_que_falta(self):
        self.env.unlink()
        self.rodar(*COMPRAR)
        self.assertEqual(self.erros, "")
        self.conferir(7, "hostinger_token.py", "PURCHASE: NOT SENT")


if __name__ == "__main__":
    unittest.main()
