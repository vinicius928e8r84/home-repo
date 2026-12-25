import os
import signal
import subprocess
import sys
import time
import unittest

import test_vps_site
from falso_vps import AQUI, ComFalsos

ANTERIOR = "# buy-domain\nserver { listen 203.0.113.7:80; server_name ex.localhost; return 410; }\n"
SUDO_SEM_ESPACO = """#!/bin/sh
if [ "$1" = "%s" ] && [ ! -e "%s/ja-falhou" ]; then
  case "$*" in *%s*) touch "%s/ja-falhou"; %s exit 1;; esac
fi
exec "$@"
"""


class RevisaoNginx(ComFalsos):
    def falha_uma_vez(self, comando, alvo, antes=""):
        (self.raiz / "sudo").write_text(SUDO_SEM_ESPACO % (comando, self.raiz, alvo, self.raiz, antes))

    def test_gravacao_pela_metade_volta_ao_que_havia(self):
        self.site.write_text(ANTERIOR)
        self.falha_uma_vez("tee", "sites/ex.localhost", 'head -c 40 > "$2";')
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 7, feito.stdout)
        self.assertEqual(self.site.read_text(), ANTERIOR)

    def test_dominio_servido_por_outro_arquivo_nao_e_tocado(self):
        pagina = self.raiz / "www/ex.localhost/index.html"
        pagina.parent.mkdir()
        pagina.write_text("site de antes")
        nova = self.raiz / "nova"
        nova.mkdir()
        (nova / "index.html").write_text("site novo")
        with open(self.raiz / "nginx.conf", "a") as config:
            config.write("server { listen 203.0.113.7:443 ssl; server_name ex.localhost; root %s; }\n" % pagina.parent)
        feito = self.rodar("vps_site.py", "ex.localhost", "--site-dir", str(nova))
        self.assertEqual((feito.returncode, pagina.read_text()), (7, "site de antes"), feito.stdout)

    def test_volta_que_o_nginx_recusa_nao_e_anunciada_como_feita(self):
        self.site.write_text(ANTERIOR)
        (self.raiz / "nginx-recusa").write_text("http")
        feito = self.rodar("vps_site.py", "ex.localhost")
        self.assertEqual(feito.returncode, 7, feito.stdout)
        self.assertNotIn("config put back", feito.stdout)

    def test_copia_dos_arquivos_que_falha_nao_termina_como_no_ar(self):
        self.assertEqual(self.rodar("vps_site.py", "ex.localhost").returncode, 0)
        nova = self.raiz / "nova"
        nova.mkdir()
        (nova / "index.html").write_text("site novo")
        self.falha_uma_vez("cp", "nova")
        feito = self.rodar("vps_site.py", "ex.localhost", "--site-dir", str(nova))
        self.assertEqual(feito.returncode, 7, feito.stdout)

    def test_interrompido_depois_de_gravar_volta_ao_que_havia(self):
        self.env["BUY_SETTLE"] = "30"
        processo = subprocess.Popen([sys.executable, "-I", str(AQUI / "vps_site.py"), "ex.localhost"], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        limite = time.time() + 20
        while not (self.raiz / "no-ar/ex.localhost").exists() and time.time() < limite:
            time.sleep(0.1)
        processo.send_signal(signal.SIGINT)
        processo.communicate(timeout=20)
        self.assertFalse(self.site.exists())


@unittest.skipUnless(os.path.exists(test_vps_site.NGINX), "nginx não está instalado")
class SitePadrao(unittest.TestCase):
    setUp, tearDown, rodar = (vars(test_vps_site.Site)[n] for n in ("setUp", "tearDown", "rodar"))

    def pagina(self):
        return subprocess.run(["curl", "-s", "http://127.0.0.1:%d/" % self.http], capture_output=True, text=True).stdout

    def test_site_novo_nao_vira_o_padrao_do_endereco(self):
        config = self.raiz / "nginx.conf"
        config.write_text(config.read_text().replace(" server { listen 127.0.0.1:%d default_server; return 200 outro; }\n" % self.http, ""))
        (self.raiz / "sites/zz-antigo").write_text("server { listen 127.0.0.1:%d; server_name antigo.invalid; return 200 antigo; }\n" % self.http)
        subprocess.run((self.nginx + " -s reload").split(), check=True)
        time.sleep(1)
        self.assertEqual(self.pagina(), "antigo")
        codigo, saida = self.rodar("ex.localhost")
        self.assertEqual(self.pagina(), "antigo", "codigo %d\n%s" % (codigo, saida))


if __name__ == "__main__":
    unittest.main()
