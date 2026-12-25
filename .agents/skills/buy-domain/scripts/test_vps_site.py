import os, socket, stat, subprocess, sys, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("vps_site.py")
NGINX = "/usr/sbin/nginx"
CERTBOT = """#!/bin/sh
echo "$@" >> "$FALSO/certbot.log"
[ -f "$FALSO/certbot-falha" ] && exit 1
while [ $# -gt 0 ]; do [ "$1" = "-d" ] && d="$2" && break; shift; done
mkdir -p "$FALSO/live/$d"
if [ -f "$FALSO/cert-quebrado" ]; then echo lixo > "$FALSO/live/$d/fullchain.pem"; echo lixo > "$FALSO/live/$d/privkey.pem"; exit 0; fi
openssl req -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -days 2 -subj "/CN=$d" -keyout "$FALSO/live/$d/privkey.pem" -out "$FALSO/live/$d/fullchain.pem" 2>/dev/null
"""


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(os.path.exists(NGINX), "nginx não está instalado")
class Site(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self.pasta.name)
        self.http, self.https = porta_livre(), porta_livre()
        for nome in ("sites", "www", "live", "tmp"):
            (self.raiz / nome).mkdir()
        (self.raiz / "certbot").write_text(CERTBOT)
        (self.raiz / "certbot").chmod(stat.S_IRWXU)
        (self.raiz / "nginx.conf").write_text(
            "pid %s/nginx.pid;\nevents {}\nhttp {\n access_log off; error_log %s/erro.log;\n client_body_temp_path %s/tmp;\n"
            " server { listen 127.0.0.1:%d default_server; return 200 outro; }\n server { listen 127.0.0.1:%d ssl default_server; ssl_reject_handshake on; }\n include %s/sites/*;\n}\n" % (self.raiz, self.raiz, self.raiz, self.http, self.https, self.raiz))
        self.nginx = "%s -p %s/ -e %s/erro.log -c %s/nginx.conf" % (NGINX, self.raiz, self.raiz, self.raiz)
        subprocess.run(self.nginx.split(), check=True)
        self.env = dict(os.environ, FALSO=str(self.raiz), BUY_SUDO="", BUY_NGINX=self.nginx, BUY_CERTBOT=str(self.raiz / "certbot"), BUY_NGINX_SITES=str(self.raiz / "sites"),
                        BUY_WWW=str(self.raiz / "www"), BUY_LE_LIVE=str(self.raiz / "live"), BUY_HTTP_PORT=str(self.http), BUY_HTTPS_PORT=str(self.https), BUY_IP="127.0.0.1",
                        BUY_CHECK_URLS="http://127.0.0.1:%d/" % self.http, BUY_RESOLVE="%d:127.0.0.1" % self.https, BUY_URL="https://%s:" + str(self.https) + "/", BUY_POLL="0.2", BUY_SETTLE="0.5", BUY_TAILSCALE="false")

    def tearDown(self):
        subprocess.run((self.nginx + " -s stop").split())
        self.pasta.cleanup()

    def rodar(self, *args):
        feito = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, env=self.env, timeout=120)
        return feito.returncode, feito.stdout

    def certbot(self):
        log = self.raiz / "certbot.log"
        return log.read_text().count("\n") if log.exists() else 0

    def curl(self, url):
        return subprocess.run(["curl", "-sk", "-o", "/dev/null", "-w", "%{http_code}", "--resolve", "ex.localhost:%d:127.0.0.1" % self.https, "--resolve", "ex.localhost:%d:127.0.0.1" % self.http, url], capture_output=True, text=True).stdout

    def test_so_com_o_nome_sobe_com_pagina_provisoria_e_https(self):
        codigo, saida = self.rodar("ex.localhost")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("ex.localhost", (self.raiz / "www/ex.localhost/index.html").read_text())
        self.assertEqual(self.curl("https://ex.localhost:%d/" % self.https), "200")
        self.assertEqual(self.curl("http://127.0.0.1:%d/" % self.http), "200")
        self.assertEqual(self.certbot(), 1)

    def test_rodar_de_novo_nao_pede_certificado_outra_vez(self):
        self.rodar("ex.localhost")
        codigo, saida = self.rodar("ex.localhost")
        self.assertEqual((codigo, self.certbot()), (0, 1), saida)

    def test_dns_ainda_nao_aponta_deixa_o_site_pronto_e_nao_chama_o_certbot(self):
        codigo, saida = self.rodar("ex.invalid")
        self.assertEqual((codigo, self.certbot()), (3, 0), saida)
        self.assertIn("waits", saida)
        self.assertTrue((self.raiz / "www/ex.invalid/index.html").exists())
        self.assertNotIn("ssl", (self.raiz / "sites/ex.invalid").read_text())
        self.assertEqual(self.curl("http://127.0.0.1:%d/" % self.http), "200")

    def test_certificado_que_o_nginx_recusa_desfaz_e_o_outro_site_segue(self):
        (self.raiz / "cert-quebrado").write_text("x")
        codigo, saida = self.rodar("ex.localhost")
        self.assertEqual(codigo, 7, saida)
        self.assertFalse((self.raiz / "sites/ex.localhost").exists())
        self.assertEqual(self.curl("http://127.0.0.1:%d/" % self.http), "200")

    def test_config_alheia_com_o_mesmo_nome_nao_e_tocada(self):
        (self.raiz / "sites/ex.localhost").write_text("server { listen %d; }\n" % porta_livre())
        codigo, saida = self.rodar("ex.localhost")
        self.assertEqual(codigo, 7, saida)
        self.assertEqual((self.raiz / "sites/ex.localhost").read_text().count("listen"), 1)
        self.assertEqual(self.certbot(), 0)

    def test_site_dir_e_copiado(self):
        origem = self.raiz / "origem"
        origem.mkdir()
        (origem / "index.html").write_text("<p>da namorada</p>")
        codigo, saida = self.rodar("ex.localhost", "--site-dir", str(origem))
        self.assertEqual(codigo, 0, saida)
        self.assertEqual((self.raiz / "www/ex.localhost/index.html").read_text(), "<p>da namorada</p>")

    def test_site_novo_que_nao_responde_200_sai_com_erro(self):
        pagina = self.raiz / "www/ex.localhost/index.html"
        pagina.parent.mkdir(parents=True)
        pagina.write_text("x")
        pagina.chmod(0)
        codigo, saida = self.rodar("ex.localhost")
        self.assertEqual(codigo, 7, saida)
        self.assertIn("403", saida)
        self.assertFalse((self.raiz / "sites/ex.localhost").exists())

    def test_outro_site_que_deixa_de_responder_desfaz(self):
        self.env["BUY_CHECK_URLS"] = "http://127.0.0.1:%d/ http://ex.localhost:%d/x" % (self.http, self.http)
        codigo, saida = self.rodar("ex.localhost")
        self.assertEqual(codigo, 7, saida)
        self.assertFalse((self.raiz / "sites/ex.localhost").exists())


if __name__ == "__main__":
    unittest.main()
