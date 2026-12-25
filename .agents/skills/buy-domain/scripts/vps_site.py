#!/usr/bin/env python3
import collections, json, os, re, shlex, socket, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from domain_name import check_domain

SUDO = shlex.split(os.environ.get("BUY_SUDO", "sudo"))
NGINX = shlex.split(os.environ.get("BUY_NGINX", "sudo /usr/sbin/nginx"))
CERTBOT = shlex.split(os.environ.get("BUY_CERTBOT", "sudo certbot"))
SITES = os.environ.get("BUY_NGINX_SITES", "/etc/nginx/sites-enabled")
WWW = os.environ.get("BUY_WWW", "/var/www")
LIVE = os.environ.get("BUY_LE_LIVE", "/etc/letsencrypt/live")
HTTP, HTTPS = os.environ.get("BUY_HTTP_PORT", "80"), os.environ.get("BUY_HTTPS_PORT", "443")
OUTROS = os.environ.get("BUY_CHECK_URLS", "https://perpetualminer.com/").split()
RESOLVE = os.environ.get("BUY_RESOLVE", "")
URL = os.environ.get("BUY_URL", "https://%s/")
TAILSCALE = shlex.split(os.environ.get("BUY_TAILSCALE", "tailscale"))
MARCA = "# buy-domain"
Mudanca = collections.namedtuple("Mudanca", "dominio arquivo antes enderecos outros")

USO = """Puts a domain live on this VPS with nginx and Let's Encrypt: vps_site.py <domain> [--site-dir DIR]

Writes /var/www/<domain> (DIR copied, or a placeholder page), an HTTP-only vhost, nginx -t, reload, certbot (webroot), the HTTPS vhost, nginx -t, reload,
then checks the new site and the sites already served. An nginx failure, another site that changes its answer, or a new site without a 200 puts the previous nginx config back and reloads. Rerun is safe: with a certificate already there it goes straight to the HTTPS vhost.
It listens only on the addresses the current nginx config already uses for ports 80 and 443 (read with nginx -T), never on every address, and stops when there is none.
After every reload it checks the sites already served and, with its certificate, the page Tailscale serves on this machine (name read from tailscale status).
Exit codes: 0 live, 3 files and HTTP vhost ready but DNS does not point here yet (A for @ and www to this VPS): rerun once it does, 7 failed (the line before says which step; the nginx config is back as it was), 10 certbot failed (called once, its reason is printed; the HTTP site stays).
"""


def parar(texto, codigo=7):
    print("STOP %d: %s" % (codigo, texto))
    sys.exit(codigo)


def rodar(comando, entrada=None):
    return subprocess.run(comando, input=entrada, capture_output=True, text=True)


def escrever(caminho, texto):
    if rodar([*SUDO, "tee", caminho], texto).returncode:
        parar("cannot write " + caminho)


def enderecos_do_nginx():
    config = re.sub("#.*", "", rodar([*NGINX, "-T"]).stdout)
    achados = re.findall(r"\blisten\s+(\[[0-9a-fA-F:.]+\]|[0-9]+(?:\.[0-9]+){3}):([0-9]+)[\s;]", config)
    por_porta = {porta: sorted({e for e, p in achados if p == porta} - {"0.0.0.0", "[::]"}) for porta in (HTTP, HTTPS)}
    for porta, enderecos in por_porta.items():
        if not enderecos:
            parar("the current nginx config has no listen with an address on port %s: a listen on every address would take the port from other services, so nothing was changed" % porta)
    return por_porta


def vhost(dominio, com_certificado, enderecos):
    raiz = "%s/%s" % (WWW, dominio)
    escuta = "".join("  listen %s:%s;\n" % (e, HTTP) for e in enderecos[HTTP])
    if com_certificado:
        escuta += "".join("  listen %s:%s ssl;\n" % (e, HTTPS) for e in enderecos[HTTPS])
        escuta += "  ssl_certificate %s/%s/fullchain.pem;\n  ssl_certificate_key %s/%s/privkey.pem;\n" % (LIVE, dominio, LIVE, dominio)
    return "%s\nserver {\n%s  server_name %s www.%s;\n  root %s;\n  index index.html;\n  server_tokens off;\n  location /.well-known/acme-challenge/ { root %s; }\n  location / { try_files $uri $uri/ =404; }\n}\n" % (MARCA, escuta, dominio, dominio, raiz, raiz)


def responde(url, nome=None):
    comando = ["curl", "-s" if url.endswith(".ts.net/") else "-sk", "-m", "20", "-o", "/dev/null", "-w", "%{http_code}"]
    if nome and RESOLVE:
        comando += ["--resolve", "%s:%s:%s" % (nome, RESOLVE.split(":")[0], RESOLVE.split(":")[1])]
    return rodar([*comando, url]).stdout.strip()


def espera_resposta(url, esperado, nome=None):
    for _ in range(10):
        codigo = responde(url, nome)
        if codigo == esperado:
            break
        time.sleep(float(os.environ.get("BUY_POLL", "1")))
    return codigo


def pagina_do_tailscale():
    try:
        nome = json.loads(rodar([*TAILSCALE, "status", "--json"]).stdout)["Self"]["DNSName"].rstrip(".")
    except (OSError, ValueError, KeyError):
        nome = ""
    if not nome:
        print("[verify] no Tailscale page found on this machine: none is checked")
    return ["https://%s/" % nome] if nome else []


def ip_desta_vps():
    if os.environ.get("BUY_IP"):
        return os.environ["BUY_IP"]
    rota = rodar(["ip", "-4", "route", "get", "192.0.2.1"]).stdout.split()
    return rota[rota.index("src") + 1] if "src" in rota else parar("cannot tell this VPS public IP: set BUY_IP")


def aponta_para_ca(dominio):
    ip = ip_desta_vps()
    for nome in (dominio, "www." + dominio):
        try:
            if socket.gethostbyname(nome) != ip:
                return False
        except OSError:
            return False
    return True


def recarregar():
    if rodar([*NGINX, "-t"]).returncode:
        return False
    feito = rodar([*NGINX, "-s", "reload"]).returncode == 0
    time.sleep(float(os.environ.get("BUY_SETTLE", "2")))
    return feito


def recolocar(m):
    if m.antes is None:
        rodar([*SUDO, "rm", "-f", m.arquivo])
    else:
        escrever(m.arquivo, m.antes)
    recarregar()
    for url, codigo in m.outros.items():
        print("[verify] %s after the config was put back: %s -> %s" % (url, codigo, espera_resposta(url, codigo)))


def publicar_arquivos(dominio, pasta):
    raiz = "%s/%s" % (WWW, dominio)
    rodar([*SUDO, "mkdir", "-p", raiz])
    if pasta:
        rodar([*SUDO, "cp", "-a", pasta.rstrip("/") + "/.", raiz])
    elif rodar([*SUDO, "test", "-f", raiz + "/index.html"]).returncode:
        escrever(raiz + "/index.html", "<!doctype html><meta charset=utf-8><title>%s</title><p>%s</p>\n" % (dominio, dominio))


def tem_certificado(dominio):
    return rodar([*SUDO, "test", "-f", "%s/%s/fullchain.pem" % (LIVE, dominio)]).returncode == 0


def pedir_certificado(dominio):
    if not aponta_para_ca(dominio):
        print("[dns] %s and www.%s do not resolve to %s yet: the site is ready and waits; add an A record for @ and one for www, then rerun." % (dominio, dominio, ip_desta_vps()))
        sys.exit(3)
    feito = rodar([*CERTBOT, "certonly", "--webroot", "-w", "%s/%s" % (WWW, dominio), "-d", dominio, "-d", "www." + dominio, "--non-interactive", "--agree-tos", "--register-unsafely-without-email", "--deploy-hook", "systemctl reload nginx"])
    if feito.returncode:
        print("[cert] " + (feito.stdout + feito.stderr).strip())
        parar("certbot failed (reason above) and is not tried again: fix the cause before the next run, Let's Encrypt limits failed tries. The HTTP site stays", 10)


def carregar(m, com_certificado):
    nome = "HTTPS" if com_certificado else "HTTP"
    escrever(m.arquivo, vhost(m.dominio, com_certificado, m.enderecos))
    if not recarregar():
        recolocar(m)
        parar("nginx -t failed with the %s vhost; config put back" % nome)
    print("[nginx] %s vhost loaded" % nome)
    for url, codigo in m.outros.items():
        agora = espera_resposta(url, codigo)
        print("[verify] %s %s -> %s" % (url, codigo, agora))
        if agora != codigo:
            recolocar(m)
            parar("%s changed its answer; config put back" % url)


def conferir(m):
    codigo = espera_resposta(URL % m.dominio, "200", m.dominio)
    print("[verify] %s -> %s" % (URL % m.dominio, codigo))
    if codigo != "200":
        recolocar(m)
        parar("the new site does not answer 200; config put back, the files and the certificate stay, rerun to retry")


def main(a):
    if not a or a[0].startswith("-"):
        sys.exit(USO)
    try:
        dominio = check_domain(a[0])
    except ValueError as erro:
        parar(str(erro))
    pasta = a[2] if len(a) > 2 and a[1] == "--site-dir" else None
    if pasta is not None and not os.path.isdir(pasta):
        parar("--site-dir %s is not a folder; nothing was changed" % pasta)
    arquivo = "%s/%s" % (SITES, dominio)
    existente = rodar([*SUDO, "cat", arquivo])
    if existente.returncode == 0 and MARCA not in existente.stdout:
        parar("%s already exists and was not written by buy-domain: not touching it" % arquivo)
    antes = existente.stdout if existente.returncode == 0 else None
    m = Mudanca(dominio, arquivo, antes, enderecos_do_nginx(), {u: responde(u) for u in OUTROS + pagina_do_tailscale()})
    publicar_arquivos(dominio, pasta)
    print("[site] files in %s/%s" % (WWW, dominio))
    if not tem_certificado(dominio):
        carregar(m, False)
        pedir_certificado(dominio)
    carregar(m, True)
    conferir(m)
    print("[done] live: " + URL % dominio)


if __name__ == "__main__":
    main(sys.argv[1:])
