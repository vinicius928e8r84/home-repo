import subprocess
import sys
import unittest

from falso_vps import AQUI, ComFalsos
from falsos_fornecedores import CONTA, D, Loja, abrir

HOSTINGER, CLOUDFLARE = "/api/domains/v1/portfolio", CONTA + "registrations"


class Comprar(ComFalsos):
    def ligar(self, **opcoes):
        self.loja = Loja(**opcoes)
        servidor, base = abrir(self.loja)
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        (self.raiz / "h.env").write_text("HOSTINGER_API_TOKEN=falso\n")
        (self.raiz / "cf.env").write_text("CF_API_TOKEN=falso\n")
        self.trava = self.raiz / "hostinger-purchases" / (D + ".json")
        self.env.update(HOSTINGER_ENV=str(self.raiz / "h.env"), HOSTINGER_API_BASE=base, CF_ENV=str(self.raiz / "cf.env"), CF_API_BASE=base + "/cf", CAMBIO_URL=base + "/cambio", COMPRAR_ESPERA="0")

    def comprar(self, *args):
        feito = self.rodar("comprar.py", D, *args)
        self.saida = feito.stdout + feito.stderr
        self.assertNotIn("Traceback", self.saida)
        return feito.returncode

    def _formatMessage(self, msg, padrao):
        return "%s\n%s" % (super()._formatMessage(msg, padrao), getattr(self, "saida", ""))

    def confere(self, codigo, compras, *trechos):
        self.assertEqual((self.comprar(), self.loja.compras()), (codigo, compras))
        for trecho in trechos:
            self.assertIn(trecho, self.saida)

    def test_hostinger_mais_barata_vai_ate_o_site_no_ar(self):
        self.ligar()
        self.confere(0, [HOSTINGER], "pronto: https://%s/ no ar" % D)
        self.assertFalse(self.loja.renova)
        self.assertEqual({z["name"]: z["records"] for z in self.loja.zona}, {n: [{"content": "127.0.0.1"}] for n in ("@", "www")})

    def test_estacionamento_sai_do_dominio_novo_e_o_email_fica(self):
        self.ligar()
        email, parado = {"name": "@", "type": "MX", "records": [{"content": "mx."}]}, {"name": "www", "type": "CNAME", "records": [{"content": "parking."}]}
        self.loja.zona = [email, parado]
        self.confere(0, [HOSTINGER])
        self.assertIn(email, self.loja.zona)
        self.assertNotIn(parado, self.loja.zona)

    def test_dominio_que_ja_era_nosso_nao_perde_registro(self):
        self.ligar()
        self.loja.nossos.add("hostinger")
        self.loja.zona = [{"name": "www", "type": "CNAME", "records": [{"content": "loja."}]}]
        self.confere(7, [], "loja.")
        self.assertEqual(len(self.loja.zona), 1)

    def test_cloudflare_mais_barata_vai_ate_o_site_no_ar(self):
        self.ligar(hostinger=5999)
        self.confere(0, [CLOUDFLARE], "pronto: https://%s/ no ar" % D)
        pedido = next(c[2] for c in self.loja.chamadas if c[:2] == ("POST", CLOUDFLARE))
        self.assertEqual(pedido, {"domain_name": D, "years": 1, "auto_renew": False})
        self.assertEqual([(r["name"], r["content"], r["proxied"]) for r in self.loja.dns], [(D, "127.0.0.1", False), ("www." + D, "127.0.0.1", False)])

    def test_cloudflare_em_andamento_espera_o_fim(self):
        self.ligar(hostinger=5999, resposta_cf=202)
        self.confere(0, [CLOUDFLARE])

    def test_rodar_de_novo_nao_compra_outra_vez(self):
        for opcoes in ({}, {"hostinger": 5999}):
            with self.subTest(opcoes):
                self.ligar(**opcoes)
                self.trava.unlink(missing_ok=True)
                self.assertEqual([self.comprar(), self.comprar()], [0, 0])
                self.assertEqual(len(self.loja.compras()), 1)
                self.assertIn("já é nosso", self.saida)

    def test_limite_de_60_reais(self):
        self.ligar(hostinger=6001, cloudflare="10.91")
        self.confere(12, [], "Nada foi comprado")
        self.ligar(hostinger=6000, cloudflare="10.91")
        self.confere(0, [HOSTINGER])

    def test_preco_que_muda_antes_do_envio_nao_compra(self):
        self.ligar(hostinger=5999, cloudflare_depois="80.00")
        self.confere(4, [], "NOT SENT")
        self.assertFalse(self.trava.exists())

    def test_dolar_fora_da_faixa_tira_a_cloudflare(self):
        self.ligar(hostinger=6001, dolar="0.50")
        self.confere(12, [], "cotação do dólar fora do esperado")

    def test_indisponivel_nos_dois(self):
        self.ligar(livre=False)
        self.confere(2, [], "Nada foi comprado")

    def test_hostinger_fora_do_ar_usa_a_cloudflare(self):
        self.ligar(hostinger_fora=True)
        self.confere(0, [CLOUDFLARE], "hostinger: fora")

    def test_sem_chave_da_cloudflare_usa_a_hostinger(self):
        self.ligar(hostinger=5999)
        (self.raiz / "cf.env").unlink()
        self.confere(0, [HOSTINGER], "cloudflare: fora")

    def test_compra_incerta_trava_os_dois_fornecedores(self):
        casos = ({"resposta_hostinger": (500, {}), "portfolio_atrasado": True}, HOSTINGER), ({"hostinger": 5999, "resposta_cf": 500}, CLOUDFLARE), ({"hostinger": 5999, "estado_cf": "action_required"}, CLOUDFLARE)
        for opcoes, caminho in casos:
            with self.subTest(opcoes):
                self.ligar(**opcoes)
                self.trava.unlink(missing_ok=True)
                self.confere(7, [caminho], "NEVER repeat" if caminho == HOSTINGER else "NÃO repita")
                self.loja.nossos.clear()
                self.confere(9, [caminho], "Nada foi enviado agora")

    def test_recusa_certa_da_cloudflare_libera_nova_tentativa(self):
        self.ligar(hostinger=5999, resposta_cf=400)
        self.confere(7, [CLOUDFLARE], "NÃO SAIU", "motivo do fornecedor")
        self.assertFalse(self.trava.exists())

    def test_renovacao_ligada_na_cloudflare_para_e_avisa(self):
        self.ligar(hostinger=5999, renova_cf=True)
        self.confere(7, [CLOUDFLARE], "COMPRA: FEITA")

    def test_resposta_estranha_do_dns_diz_que_esta_comprado_e_continua_depois(self):
        self.ligar(hostinger=5999, dns_estranho=True)
        self.confere(11, [CLOUDFLARE], "COMPRA: FEITA")
        self.loja.opcoes["dns_estranho"] = False
        self.confere(0, [CLOUDFLARE], "pronto")

    def test_duas_ao_mesmo_tempo_compram_uma_vez(self):
        self.ligar(hostinger=5999)
        comando = [sys.executable, "-I", str(AQUI / "comprar.py"), D]
        juntas = [subprocess.Popen(comando, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(3)]
        for processo in juntas:
            processo.wait(120)
        self.assertEqual(self.loja.compras(), [CLOUDFLARE])

    def test_so_preco_e_erros_de_entrada_nao_compram(self):
        self.ligar()
        self.assertEqual([self.comprar("--so-preco"), self.comprar("--pasta", "/nao/existe"), self.rodar("comprar.py", "nome ruim").returncode], [0, 7, 2])
        self.assertEqual(self.loja.compras(), [])


if __name__ == "__main__":
    unittest.main()
