#!/usr/bin/env python3
import http.client, json, os, re, secrets, subprocess, sys, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hostinger_token as ht  # noqa: E402

USO = """One-use page on the tailnet where the owner pastes the Hostinger API token: ligar_hostinger.py [--host IP] [--porta N] [--horas H] [--https]

Prints one line with the link (host defaults to this machine's tailnet IP, port 8492, 24 h by default, the page states the real time). The page accepts one successful POST of the same origin, tests the token
with read-only calls, saves it with hostinger_token.gravar (mode 600), shows whether a payment method exists, and then shuts the server down. Nothing is bought.
"""

PAGINA = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>Ligar a Hostinger</title>
<style>body{font:18px/1.45 system-ui,sans-serif;margin:0;background:#f4f6f8;color:#14202b}main{max-width:620px;margin:0 auto;padding:18px}
section{background:#fff;border-radius:12px;padding:16px 18px;margin:0 0 14px;box-shadow:0 1px 3px #0002}h1{font-size:26px;margin:6px 0 14px}h2{font-size:20px;margin:0 0 8px}
ol{padding-left:22px;margin:6px 0}li{margin:6px 0}a.b,button{display:block;width:100%;box-sizing:border-box;text-align:center;font:inherit;font-weight:600;padding:14px;border-radius:10px;border:0;background:#5b3df5;color:#fff;text-decoration:none;margin:10px 0}
input{display:block;width:100%;box-sizing:border-box;font:inherit;padding:12px;border:2px solid #9aa7b4;border-radius:10px}button:disabled{opacity:.5}
#r{margin-top:10px}.ok{background:#e3f6e8;border:2px solid #1e9e45;color:#0b5a25;border-radius:10px;padding:12px}.erro{background:#fdeaea;border:2px solid #c0392b;color:#7a1c12;border-radius:10px;padding:12px}.aviso{background:#fff4dd;border:2px solid #d99a00;border-radius:10px;padding:12px;margin-top:8px}</style>
<main><h1>Ligar a Hostinger</h1>
<section><h2>O que é</h2><p>Uma página temporária, só sua, para entregar ao nosso assistente a chave que ele precisa para comprar e configurar domínios na sua conta da Hostinger. Ela funciona uma vez, vale __VALE__ e se desliga sozinha depois de ligar.</p></section>
<section><h2>O que você faz</h2><ol>
<li>Toque no botão roxo e entre na sua conta da Hostinger.</li>
<li>Na página que abrir (menu API), crie uma chave e copie.</li>
<li>Volte aqui, cole a chave no campo e toque em Ligar.</li></ol>
<a class="b" href="https://hpanel.hostinger.com/profile/api" target="_blank" rel="noopener noreferrer">Abrir a Hostinger (chave de API)</a>
<p>O cartão fica guardado só na Hostinger: aqui nunca vemos nem guardamos os dados dele, só se existe um. Nada é comprado sem o seu sim no preço, que você vê antes, em outro passo.</p></section>
<section id="s"><form id="f" autocomplete="off"><label for="c"><b>Cole a chave aqui</b> (ela não aparece)</label>
<input id="c" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" required><button id="b" type="submit">Ligar</button></form><div id="r" role="status"></div></section></main>
<script>
const f=document.getElementById('f'),c=document.getElementById('c'),b=document.getElementById('b'),r=document.getElementById('r');
f.addEventListener('submit',async e=>{e.preventDefault();b.disabled=true;r.className='';r.textContent='Testando...';let d;
try{const x=await fetch('/__CAMINHO__/ligar',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({chave:c.value}),credentials:'omit',cache:'no-store',redirect:'error'});d=await x.json()}catch(_){d={ok:false,erro:'Não consegui falar com o servidor.'}}
c.value='';b.disabled=false;
if(d.ok){f.hidden=true;r.className='ok';r.textContent='';
r.textContent='Pronto, ligou. Cartão salvo: '+(d.pagamento?'sim.':'não.');
if(!d.pagamento){const a=document.createElement('a');a.className='b';a.href='https://hpanel.hostinger.com/';a.target='_blank';a.rel='noopener noreferrer';a.textContent='Abrir a Hostinger e guardar um cartão (menu de cobrança ou pagamentos)';r.append(a)}}
else{r.className='erro';r.textContent=d.erro||'Não deu certo.'}});
</script></html>"""

FORMATO = re.compile(r"[A-Za-z0-9._|+/=-]{16,512}")


class SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


ABRIR = urllib.request.build_opener(SemRedirecionar).open


def ler(token, caminho):
    pedido = urllib.request.Request(ht.BASE + caminho, headers={"Authorization": "Bearer " + token, "Accept": "application/json", "User-Agent": "buy-domain/1"})
    try:
        with ABRIR(pedido, timeout=30) as resposta:
            return resposta.status, json.load(resposta)
    except urllib.error.HTTPError as erro:
        return erro.code, None


def cartoes(corpo):
    lista = corpo.get("data", []) if isinstance(corpo, dict) else corpo
    if not isinstance(lista, list):
        return []
    return [c for c in lista if isinstance(c, dict) and not c.get("is_expired") and not c.get("is_suspended")]


def testar(token):
    try:
        estado, pagamentos = ler(token, "/api/billing/v1/payment-methods")
        _, perfis = ler(token, "/api/domains/v1/whois")
    except (OSError, ValueError, http.client.HTTPException):
        return {"ok": False, "erro": "A Hostinger não respondeu. Tente de novo em um minuto; a chave pode estar certa."}
    if estado in (401, 403):
        return {"ok": False, "recusada": True, "erro": "A Hostinger não aceitou essa chave. Crie outra e cole de novo."}
    if estado != 200:
        return {"ok": False, "erro": "A Hostinger respondeu com erro (%d). Tente de novo em um minuto; a chave pode estar certa." % estado}
    ht.gravar(token)
    return {"ok": True, "pagamento": bool(cartoes(pagamentos)), "perfis": ht.quantos(perfis)}


class Pedido(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def responder(self, codigo, corpo, tipo="application/json"):
        dados = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
        self.send_response(codigo)
        for nome, valor in (("Content-Type", tipo + "; charset=utf-8"), ("Content-Length", str(len(dados))), ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                            ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; base-uri 'none'"), ("X-Frame-Options", "DENY")):
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(dados)

    def valido(self, rota):
        return self.path == "/%s%s" % (self.server.caminho, rota) and time.time() < self.server.prazo

    def mesma_origem(self):
        esquemas = ("http", "https") if self.server.https else ("http",)
        return self.headers.get("Origin") in [e + "://" + (self.headers.get("Host") or "?") for e in esquemas] and self.headers.get("Sec-Fetch-Site", "same-origin") == "same-origin"

    def do_GET(self):
        if not self.valido(""):
            return self.responder(404, b"", "text/plain")
        self.responder(200, PAGINA.replace("__CAMINHO__", self.server.caminho).replace("__VALE__", self.server.vale).encode(), "text/html")

    def do_POST(self):
        if not self.valido("/ligar"):
            return self.responder(404, {"ok": False})
        if not self.mesma_origem():
            return self.responder(403, {"ok": False, "erro": "Origem não permitida."})
        try:
            chave = str(json.loads(self.rfile.read(max(0, min(int(self.headers.get("Content-Length") or 0), 2000)))).get("chave", "")).strip()
        except (ValueError, AttributeError):
            chave = ""
        if not FORMATO.fullmatch(chave):
            return self.responder(200, {"ok": False, "erro": "Isso não parece uma chave. Copie de novo, inteira."})
        self.server.ligar(self, chave)


class Servidor(ThreadingHTTPServer):
    def __init__(self, endereco, prazo, https=False):
        super().__init__(endereco, Pedido)
        self.caminho, self.prazo, self.erros, self.trava = secrets.token_urlsafe(16), time.time() + prazo, 0, threading.Lock()
        self.vale, self.https = por_extenso(prazo), https

    def handle_error(self, *args):
        pass

    def ligar(self, pedido, chave):
        with self.trava:
            resultado = {"ok": False}
            try:
                resultado = testar(chave)
                self.erros += bool(resultado.get("recusada"))
                if not resultado["ok"] and self.erros >= 5:
                    resultado["erro"] += " Esta página fechou; peça outro link."
                pedido.responder(200, resultado)
            finally:
                if resultado["ok"] or self.erros >= 5:
                    threading.Thread(target=self.shutdown, daemon=True).start()


def por_extenso(segundos):
    horas = segundos / 3600
    if horas >= 1:
        return "%g hora%s" % (round(horas, 1), "" if round(horas, 1) == 1 else "s")
    return "%d minutos" % max(1, round(segundos / 60))


def opcao(args, nome, padrao):
    return args[args.index(nome) + 1] if nome in args else padrao


def main(args):
    if "-h" in args or "--help" in args:
        return print(USO)
    host = opcao(args, "--host", None) or subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True).stdout.split()[0]
    servidor = Servidor((host, int(opcao(args, "--porta", "8492"))), float(opcao(args, "--horas", "24")) * 3600, "--https" in args)
    threading.Timer(servidor.prazo - time.time(), servidor.shutdown).start()
    print("http://%s:%d/%s" % (host, servidor.server_port, servidor.caminho), flush=True)
    servidor.serve_forever()
    print("closed", flush=True)
    os._exit(0)


if __name__ == "__main__":
    main(sys.argv[1:])
