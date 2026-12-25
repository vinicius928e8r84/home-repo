import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
MOTIVO_DO_CERTBOT = "Detail: 203.0.113.7: Invalid response from http://ex.localhost/.well-known/acme-challenge/abc: 404"
FERRAMENTA = """#!%s -I
import json, os, shutil, sys, time
from pathlib import Path
nome, args, raiz = Path(sys.argv[0]).name, sys.argv[1:], Path(sys.argv[0]).parent
with open(raiz / "chamadas.log", "a") as log:
    log.write(json.dumps([nome, *args]) + "\\n")
sites = {f.name: f.read_text() for f in sorted((raiz / "sites").iterdir())}


def nginx():
    if "-T" in args:
        print((raiz / "nginx.conf").read_text() + "".join(sites.values()))
        return
    if "-t" in args:
        with open(raiz / "versoes.log", "a") as log:
            log.write(json.dumps(sites) + "\\n")
        recusa = raiz / "nginx-recusa"
        tipos = {"https" if " ssl;" in texto else "http" for texto in sites.values()}
        with open(raiz / "conferidos.log", "a") as log:
            log.write(" ".join(sorted(tipos)) + "\\n")
        sys.exit(1 if recusa.exists() and recusa.read_text() in tipos else 0)
    if (raiz / "recarga-lenta").exists():
        if os.fork():
            return
        os.closerange(0, 3)
        time.sleep(0.4)
    shutil.rmtree(raiz / "no-ar", ignore_errors=True)
    shutil.copytree(raiz / "sites", raiz / "no-ar")


def certbot():
    if (raiz / "certbot-falha").exists():
        print((raiz / "certbot-falha").read_text())
        print("Some challenges have failed. " + "See the logfile for more details. " * 8, file=sys.stderr)
        sys.exit(1)
    pasta = raiz / "live" / args[args.index("-d") + 1]
    pasta.mkdir(parents=True)
    (pasta / "fullchain.pem").write_text("falso")


def tailscale():
    print(json.dumps({"Self": {"DNSName": "painel.exemplo.ts.net."}}))


def painel():
    derruba = raiz / "derruba-painel"
    tipos = {"https" if " ssl;" in f.read_text() else "http" for f in (raiz / "no-ar").glob("*")}
    tomada = derruba.exists() and derruba.read_text() in tipos
    print("000" if tomada and "-sk" not in args else "200")


def curl():
    if ".ts.net" in args[-1]:
        return painel()
    site = raiz / "no-ar" / args[-1].split("/")[2].split(":")[0]
    codigo = raiz / "codigo"
    no_ar = site.exists() and " ssl;" in site.read_text()
    print((codigo.read_text() if codigo.exists() else "200") if no_ar else "000")


def hostinger():
    sys.exit(0)


def sudo():
    os.execvp(args[0], args)


globals()[nome]()
""" % sys.executable


ENDERECOS = ("203.0.113.7", "127.0.0.1", "[2001:db8::1]")
CONFIG_ATUAL = "server {\n%s  server_name outro.invalid;\n}\n" % "".join("  listen %s:80;\n  listen %s:443 ssl;\n" % (e, e) for e in ENDERECOS)


class ComFalsos(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        for nome in ("sites", "www", "live"):
            (self.raiz / nome).mkdir()
        for nome in ("nginx", "certbot", "curl", "sudo", "hostinger", "tailscale"):
            (self.raiz / nome).write_text(FERRAMENTA)
            (self.raiz / nome).chmod(stat.S_IRWXU)
        (self.raiz / "nginx.conf").write_text(CONFIG_ATUAL)
        self.site = self.raiz / "sites/ex.localhost"
        self.env = dict(os.environ, PATH="%s:%s" % (self.raiz, os.environ["PATH"]), HOME=str(self.raiz), BUY_SUDO=str(self.raiz / "sudo"), BUY_NGINX=str(self.raiz / "nginx"),
                        BUY_CERTBOT=str(self.raiz / "certbot"), BUY_NGINX_SITES=str(self.raiz / "sites"), BUY_WWW=str(self.raiz / "www"), BUY_LE_LIVE=str(self.raiz / "live"),
                        BUY_IP="127.0.0.1", GO_IP="127.0.0.1", GO_HOSTINGER=str(self.raiz / "hostinger"), BUY_CHECK_URLS="", BUY_TAILSCALE=str(self.raiz / "tailscale"), BUY_SETTLE="0", BUY_POLL="0", GO_WAIT="0")

    def rodar(self, script, *args):
        return subprocess.run([sys.executable, "-I", str(AQUI / script), *args], capture_output=True, text=True, env=self.env, timeout=120)

    def chamadas(self, ferramenta=None):
        log = self.raiz / "chamadas.log"
        todas = [json.loads(linha) for linha in log.read_text().splitlines()] if log.exists() else []
        return [c for c in todas if ferramenta in (None, c[0])]

    def versoes(self):
        log = self.raiz / "versoes.log"
        return [json.loads(linha)["ex.localhost"] for linha in log.read_text().splitlines()] if log.exists() else []

    def conferidos(self):
        log = self.raiz / "conferidos.log"
        return log.read_text().splitlines() if log.exists() else []
