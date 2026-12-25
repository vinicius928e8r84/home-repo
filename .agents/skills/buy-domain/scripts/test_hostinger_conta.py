import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apoio_hostinger import COMPRAR, PRECO, CasoHostinger  # noqa: E402


class Conta(CasoHostinger):
    def test_compra_confirmada_liga_privacidade_desliga_renovacao_e_le_de_volta(self):
        codigo, saida = self.rodar(*COMPRAR)
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(len(self.compras()), 1)
        self.assertEqual(self.compras()[0][2], {"domain": "ex.shop", "item_id": PRECO["id"]})
        self.assertIn("privacy: True", saida)
        self.assertIn("auto-renewal: False", saida)

    def test_privacidade_que_nao_ligou_falha_alto(self):
        codigo, saida = self.rodar(*COMPRAR, sem_privacidade=True)
        self.assertEqual(codigo, 7, saida)
        self.assertIn("privacy must be on", saida)

    def test_dns_poe_o_ip_em_arroba_e_www_e_guarda_o_email(self):
        codigo, saida = self.rodar("dns", "ex.shop", "203.0.113.7")
        self.assertEqual(codigo, 0, saida)
        zona = {(z["name"], z["type"]): [r["content"] for r in z["records"]] for z in self.estado.zona}
        self.assertEqual(zona[("@", "A")], ["203.0.113.7"])
        self.assertEqual(zona[("www", "A")], ["203.0.113.7"])
        self.assertEqual(zona[("@", "MX")], ["mx.mail."])
        corpo = [c for c in self.estado.chamadas if c[0] == "PUT"][0][2]
        self.assertEqual({z["type"] for z in corpo["zone"]}, {"A"})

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

    def test_dns_mostra_o_registro_que_conflita_e_nao_diz_que_deu_certo(self):
        for nome, tipo, valor in (("@", "AAAA", "2001:db8::1"), ("@", "ALIAS", "outro.example."), ("www", "CNAME", "outro.example."), ("www", "AAAA", "2001:db8::1")):
            with self.subTest(nome=nome, tipo=tipo):
                codigo, saida = self.rodar("dns", "ex.shop", "203.0.113.7", zona=[{"name": nome, "type": tipo, "records": [{"content": valor}]}])
                self.assertEqual(codigo, 7, saida)
                self.assertIn("%s %s %s" % (nome, tipo, valor), saida)
                self.assertNotIn("dns: @ and www ->", saida)
                self.assertEqual([c for c in self.estado.chamadas if c[0] == "PUT"], [])

    def test_dns_aceita_registro_que_nao_conflita(self):
        outros = [{"name": "blog", "type": "CNAME", "records": [{"content": "outro.example."}]}, {"name": "@", "type": "TXT", "records": [{"content": "v=spf1"}]}]
        codigo, saida = self.rodar("dns", "ex.shop", "203.0.113.7", zona=outros)
        self.assertEqual(codigo, 0, saida)

    def test_renovacao_que_nao_desligou_falha_alto(self):
        codigo, saida = self.rodar(*COMPRAR, renovacao_teimosa=True)
        self.assertEqual(codigo, 7, saida)
        self.assertIn("auto-renewal: True", saida)
        self.assertIn("auto-renewal off", saida)

    def test_dns_troca_o_ip_antigo_em_vez_de_somar(self):
        antigos = [{"name": nome, "type": "A", "records": [{"content": "198.51.100.1"}]} for nome in ("@", "www")]
        codigo, saida = self.rodar("dns", "ex.shop", "203.0.113.7", zona=antigos)
        self.assertEqual(codigo, 0, saida)
        self.assertEqual([z["records"] for z in self.estado.zona if z["type"] == "A"], [[{"content": "203.0.113.7"}]] * 2)


if __name__ == "__main__":
    unittest.main()
