import re
import unittest

from falso_vps import ENDERECOS, MOTIVO_DO_CERTBOT, ComFalsos

ANTERIOR = "# buy-domain\nserver { listen 80; server_name ex.localhost; return 410; }\n"


class SiteComFalsos(ComFalsos):
    def test_certificado_renovado_recarrega_o_nginx(self):
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        chamada = self.chamadas("certbot")[0]
        self.assertIn("--deploy-hook", chamada)
        self.assertEqual(chamada[chamada.index("--deploy-hook") + 1], "systemctl reload nginx")

    def test_falha_do_certbot_chama_uma_vez_e_diz_o_motivo_com_codigo_proprio(self):
        (self.raiz / "certbot-falha").write_text(MOTIVO_DO_CERTBOT)
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual((feito.returncode, len(self.chamadas("certbot"))), (10, 1), feito.stdout)
        self.assertIn(MOTIVO_DO_CERTBOT, feito.stdout)

    def test_dns_que_nao_chegou_segue_com_codigo_3_e_nao_chama_o_certbot(self):
        self.env["BUY_IP"] = "192.0.2.9"
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual((feito.returncode, self.chamadas("certbot")), (3, []), feito.stdout)

    def test_site_dir_que_nao_existe_e_erro_antes_de_gravar(self):
        feito = self.rodar("vps_site.py", "ex.localhost", "--site-dir", str(self.raiz / "nao-existe"))
        self.assertEqual((feito.returncode, self.chamadas()), (7, []), feito.stdout)
        self.assertIn("nao-existe", feito.stdout)

    def test_rodar_de_novo_no_ar_nunca_passa_pela_versao_so_http(self):
        self.assertEqual(self.rodar("vps_site.py", "ex.localhost").returncode, 0)
        self.assertEqual(self.conferidos(), ["http", "https"])
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        self.assertEqual(self.conferidos(), ["http", "https", "https"])
        self.assertEqual(len(self.chamadas("certbot")), 1)

    def test_site_novo_sem_200_volta_a_nao_ter_config(self):
        (self.raiz / "codigo").write_text("403")
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 7, feito.stdout)
        self.assertIn("403", feito.stdout)
        self.assertFalse(self.site.exists())
        self.assertFalse((self.raiz / "no-ar/ex.localhost").exists(), "o nginx não recarregou")

    def test_site_que_ja_tinha_config_e_perde_o_200_volta_a_anterior(self):
        self.site.write_text(ANTERIOR)
        (self.raiz / "codigo").write_text("500")
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 7, feito.stdout)
        self.assertEqual(self.site.read_text(), ANTERIOR)
        self.assertEqual((self.raiz / "no-ar/ex.localhost").read_text(), ANTERIOR)

    def test_nginx_que_recusa_a_versao_http_volta_ao_que_havia(self):
        (self.raiz / "nginx-recusa").write_text("http")
        for antes in (None, ANTERIOR.replace("80;", "80 ssl;")):
            with self.subTest(antes=antes):
                if antes:
                    self.site.write_text(antes)
                feito = self.rodar("vps_site.py", "ex.localhost")
                self.assertEqual((feito.returncode, self.chamadas("certbot")), (7, []), feito.stdout)
                self.assertIn("HTTP vhost; config put back", feito.stdout)
                self.assertEqual(self.site.read_text() if self.site.exists() else None, antes)

    def escutas(self, versao):
        return sorted(re.findall(r"listen ([^;]+);", versao))

    def test_nunca_escuta_em_todos_os_enderecos_so_nos_da_configuracao_atual(self):
        self.assertEqual(self.rodar("vps_site.py", "ex.localhost").returncode, 0)
        http, https = self.versoes()
        porta_80 = [e + ":80" for e in ENDERECOS]
        self.assertEqual(self.escutas(http), sorted(porta_80))
        self.assertEqual(self.escutas(https), sorted(porta_80 + [e + ":443 ssl" for e in ENDERECOS]))

    def test_curinga_na_configuracao_atual_nao_e_copiado(self):
        curingas = "server { listen 80; listen [::]:80; listen 443 ssl; listen [::]:443 ssl; listen *:443 ssl; listen 0.0.0.0:443 ssl; }\n# listen 198.51.100.1:443 ssl;\n"
        with open(self.raiz / "nginx.conf", "a") as config:
            config.write(curingas + "server { listen 198.51.100.2:8443 ssl; }\n")
        self.assertEqual(self.rodar("vps_site.py", "ex.localhost").returncode, 0)
        self.assertEqual({e.split()[0].rsplit(":", 1)[0] for v in self.versoes() for e in self.escutas(v)}, set(ENDERECOS))

    def test_sem_endereco_na_configuracao_atual_para_antes_de_gravar(self):
        (self.raiz / "nginx.conf").write_text("server { listen 80; listen 443 ssl; }\n")
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual((feito.returncode, self.versoes(), self.site.exists()), (7, [], False), feito.stdout)
        self.assertIn("no listen with an address", feito.stdout)

    def test_certbot_so_emite_e_nunca_escreve_configuracao_do_nginx(self):
        self.rodar("vps_site.py", "ex.localhost")
        chamada = self.chamadas("certbot")[0]
        self.assertEqual(chamada[1:3], ["certonly", "--webroot"])
        self.assertFalse({"--nginx", "-i", "--installer", "run", "install"} & set(chamada))

    def test_pagina_do_tailscale_e_conferida_depois_de_cada_mudanca(self):
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        self.assertEqual(feito.stdout.count("[verify] https://painel.exemplo.ts.net/ 200 -> 200"), 2, feito.stdout)

    def test_pagina_do_tailscale_que_cai_em_qualquer_mudanca_desfaz(self):
        for fase, pedidos in (("http", 0), ("https", 1)):
            with self.subTest(fase=fase):
                (self.raiz / "derruba-painel").write_text(fase)
                feito = self.rodar("vps_site.py", "ex.localhost")
                self.assertEqual((feito.returncode, len(self.chamadas("certbot"))), (7, pedidos), feito.stdout)
                self.assertIn("https://painel.exemplo.ts.net/ changed its answer; config put back", feito.stdout)
                self.assertIn("https://painel.exemplo.ts.net/ after the config was put back: 200 -> 200", feito.stdout)
                self.assertFalse(self.site.exists())

    def test_pagina_que_so_cai_quando_a_recarga_termina_tambem_desfaz(self):
        (self.raiz / "derruba-painel").write_text("http")
        (self.raiz / "recarga-lenta").write_text("")
        self.env["BUY_SETTLE"] = "1"
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual((feito.returncode, self.chamadas("certbot")), (7, []), feito.stdout)

    def test_maquina_sem_tailscale_publica_e_avisa_que_nao_conferiu(self):
        self.env["BUY_TAILSCALE"] = str(self.raiz / "nao-existe")
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        self.assertIn("no Tailscale page found", feito.stdout)

    def test_nginx_que_recusa_a_versao_https_volta_ao_que_havia(self):
        (self.raiz / "nginx-recusa").write_text("https")
        for antes in (None, ANTERIOR):
            with self.subTest(antes=antes):
                if antes:
                    self.site.write_text(antes)
                feito = self.rodar("vps_site.py", "ex.localhost")
                self.assertEqual(feito.returncode, 7, feito.stdout)
                self.assertIn("HTTPS vhost; config put back", feito.stdout)
                self.assertEqual(self.site.read_text() if self.site.exists() else None, antes)


if __name__ == "__main__":
    unittest.main()
