#!/usr/bin/env python3
import contextlib, http.client, json, os, re, shlex, socket, sys, urllib.error, urllib.request
from decimal import Decimal, InvalidOperation

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from domain_name import check_domain  # noqa: E402

ENV = os.path.expanduser(os.environ.get("HOSTINGER_ENV", "~/.config/firstmate-secrets/hostinger.env"))
BASE = os.environ.get("HOSTINGER_API_BASE", "https://developers.hostinger.com")
TRAVAS = os.path.join(os.path.dirname(os.path.abspath(ENV)), "hostinger-purchases")
RECUSAS_CERTAS = (401, 422)
NUNCA_SAIU = (ConnectionRefusedError, socket.gaierror)
ESPERA = float(os.environ.get("HOSTINGER_TIMEOUT", "40"))

USO = """Hostinger domain helper for the buy-domain skill. Standard library only.

  hostinger.py buy <domain> [--confirm-price X.XX]   first run prints the live price and stops (exit 4); buys only when X.XX equals it
  hostinger.py status <domain>                       portfolio entry, privacy and auto-renewal read back
  hostinger.py dns <domain> <ip>                     A records for @ and www; other records (mail) are kept

Prices are the first year, without VAT. Token: HOSTINGER_API_TOKEN in ~/.config/firstmate-secrets/hostinger.env (hostinger_token.py saves it).
A purchase is sent at most once per domain: hostinger-purchases/<domain>.json, next to the token file, is written before sending and blocks every later run.
Exit codes: 0 done, 2 not available or not a domain name, 4 price shown or differs, 7 failed (after a purchase was sent: never repeat, run status), 8 payment method or WHOIS profile missing, 9 a purchase was already sent and its result is unknown (nothing sent now).
"""


def parar(codigo, texto):
    print("STOP %d: %s" % (codigo, texto))
    sys.exit(codigo)


def token():
    for linha in open(ENV):
        chave, _, valor = linha.strip().partition("=")
        if chave == "HOSTINGER_API_TOKEN":
            return valor
    parar(7, "HOSTINGER_API_TOKEN missing in %s: run hostinger_token.py" % ENV)


class SemDesvio(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def chamar(metodo, caminho, corpo=None):
    cabecalhos = {"Authorization": "Bearer " + token(), "Accept": "application/json", "Content-Type": "application/json", "User-Agent": "buy-domain/1"}
    pedido = urllib.request.Request(BASE + caminho, json.dumps(corpo).encode() if corpo is not None else None, cabecalhos, method=metodo)
    try:
        with urllib.request.build_opener(SemDesvio).open(pedido, timeout=ESPERA) as resposta:
            return resposta.status, json.loads(resposta.read() or "null")
    except urllib.error.HTTPError as erro:
        return erro.code, None


def ler(caminho):
    estado, dados = chamar("GET", caminho)
    if estado != 200:
        parar(7, "Hostinger answered %s to %s" % (estado, caminho))
    return dados


def preco_valido(preco):
    inteiros = all(type(preco.get(campo)) is int and preco[campo] >= 0 for campo in ("first_period_price", "price"))
    return inteiros and all(isinstance(preco.get(campo), str) and preco[campo] for campo in ("currency", "id"))


def dinheiro(centavos):
    return Decimal(centavos) / 100


def numero(texto):
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        return None
    return valor if valor.is_finite() else None


def preco_ao_vivo(dominio):
    sufixo = dominio.split(".", 1)[1]
    este_sufixo = re.compile(r"(?<![a-z0-9.-])\.%s(?![a-z0-9.-])" % re.escape(sufixo))
    achados = []
    for item in ler("/api/billing/v1/catalog"):
        if str(item.get("category", "")).upper() != "DOMAIN" or not este_sufixo.search(item.get("name", "").lower()):
            continue
        achados += [(p, item) for p in item.get("prices", []) if p.get("period") == 1 and str(p.get("period_unit", "")).lower().startswith("year")]
    if len(achados) != 1:
        parar(7, "cannot find exactly one 1-year catalog price for .%s (found %d)" % (sufixo, len(achados)))
    preco = achados[0][0]
    if not preco_valido(preco):
        parar(7, "malformed price in the catalog, nothing was bought: %s" % json.dumps(preco))
    return preco


def conferir_conta(dominio):
    sufixo = dominio.split(".", 1)[1]
    if not [m for m in ler("/api/billing/v1/payment-methods") if not m.get("is_expired") and not m.get("is_suspended")]:
        parar(8, "no usable payment method on the Hostinger account: add a card in hPanel")
    if not [w for w in ler("/api/domains/v1/whois") if w.get("tld") in (sufixo, None, "")]:
        parar(8, "no WHOIS profile for .%s on the account: create the owner details in hPanel" % sufixo)


def no_portfolio(dominio):
    return any(d.get("domain") == dominio for d in ler("/api/domains/v1/portfolio"))


def assinatura_de_nome_igual(dominio):
    iguais = [d.get("id") for d in ler("/api/billing/v1/subscriptions") if str(d.get("name")).lower() == dominio]
    return iguais[0] if len(iguais) == 1 else None


def renovacao(assinatura_id):
    return next((d.get("is_auto_renewed") for d in ler("/api/billing/v1/subscriptions") if d.get("id") == assinatura_id), None)


def ajustar(dominio, assinatura_id=None):
    assinatura_id = assinatura_id or assinatura_guardada(dominio) or assinatura_de_nome_igual(dominio)
    if assinatura_id:
        chamar("DELETE", "/api/billing/v1/subscriptions/%s/auto-renewal/disable" % assinatura_id)
    chamar("PUT", "/api/domains/v1/portfolio/%s/privacy-protection" % dominio)
    ficha = ler("/api/domains/v1/portfolio/" + dominio)
    print("privacy: %s" % ficha.get("is_privacy_protected"))
    if not assinatura_id:
        parar(7, "cannot tell which subscription belongs to %s, so no subscription was changed: turn its auto-renewal off in hPanel (the domain itself is bought)" % dominio)
    renova = renovacao(assinatura_id)
    print("auto-renewal: %s" % renova)
    if ficha.get("is_privacy_protected") is not True or renova is not False:
        parar(7, "privacy must be on and auto-renewal off; fix it in hPanel (the domain itself is bought)")


def arquivo_da_trava(dominio):
    return os.path.join(TRAVAS, dominio + ".json")


def recusar_repeticao(dominio):
    caminho = arquivo_da_trava(dominio)
    parar(9, """a purchase of %s was already sent, its result is unknown and the domain is not in the portfolio. Nothing was sent now.
Record: %s
The account owner checks hPanel: the domain list, the orders and the card charges.
- The order exists, is processing or was charged: do not buy again. Finish it in hPanel, then run: hostinger.py status %s
- No order and no charge: the owner releases it by hand with: rm %s
  and only then run buy again.""" % (dominio, caminho, dominio, shlex.quote(caminho)))


def sincronizar_pasta(pasta):
    descritor = os.open(pasta, os.O_RDONLY)
    try:
        os.fsync(descritor)
    finally:
        os.close(descritor)


def gravar_trava(dominio, preco):
    try:
        descritor = os.open(arquivo_da_trava(dominio), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        recusar_repeticao(dominio)
    with os.fdopen(descritor, "w") as arquivo:
        json.dump({"domain": dominio, "item_id": preco["id"]}, arquivo)
        arquivo.flush()
        os.fsync(arquivo.fileno())


def travar(dominio, preco):
    try:
        os.makedirs(TRAVAS, mode=0o700, exist_ok=True)
        sincronizar_pasta(os.path.dirname(TRAVAS))
        gravar_trava(dominio, preco)
        sincronizar_pasta(TRAVAS)
    except OSError as erro:
        parar(7, "cannot record the purchase in %s (%s): nothing was sent" % (TRAVAS, type(erro).__name__))


def guardar_assinatura(dominio, assinatura_id):
    caminho = arquivo_da_trava(dominio)
    try:
        with open(caminho + ".novo", "w") as arquivo:
            json.dump({"domain": dominio, "subscription_id": assinatura_id}, arquivo)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(caminho + ".novo", caminho)
    except OSError as erro:
        print("warning: subscription %s not saved in %s (%s)" % (assinatura_id, caminho, type(erro).__name__))


def assinatura_guardada(dominio):
    try:
        with open(arquivo_da_trava(dominio)) as arquivo:
            return json.load(arquivo).get("subscription_id")
    except (OSError, ValueError):
        return None


def nada_foi_comprado(dominio, motivo):
    with contextlib.suppress(OSError):
        os.unlink(arquivo_da_trava(dominio))
    parar(7, "%s: nothing was bought; fix the cause and run buy again" % motivo)


def enviar_compra(dominio, preco):
    travar(dominio, preco)
    try:
        estado, pedido = chamar("POST", "/api/domains/v1/portfolio", {"domain": dominio, "item_id": preco["id"]})
    except (OSError, http.client.HTTPException, ValueError) as erro:
        if isinstance(getattr(erro, "reason", None), NUNCA_SAIU):
            nada_foi_comprado(dominio, "could not connect to Hostinger")
        parar(7, "purchase was sent and the answer was lost (%s): NEVER repeat; run: hostinger.py status %s" % (type(erro).__name__, dominio))
    if estado in RECUSAS_CERTAS:
        nada_foi_comprado(dominio, "Hostinger refused the purchase (HTTP %s)" % estado)
    if isinstance(pedido, dict) and pedido.get("subscription_id"):
        guardar_assinatura(dominio, pedido["subscription_id"])
    if estado != 200 or not isinstance(pedido, dict):
        parar(7, "purchase answered %s (202 means payment still processing): NEVER repeat; run: hostinger.py status %s and check hPanel" % (estado, dominio))
    if pedido.get("status") != "completed":
        parar(7, "order status is %s, not completed: the domain is not bought yet; NEVER repeat; check the order in hPanel, then run: hostinger.py status %s" % (pedido.get("status"), dominio))
    print("ordered %s for %s %.2f without VAT (status completed)" % (dominio, preco["currency"], dinheiro(preco["first_period_price"])))
    return pedido


def comprar(dominio, confirmado):
    if no_portfolio(dominio):
        print("already in the portfolio, no purchase")
        return ajustar(dominio)
    if os.path.lexists(arquivo_da_trava(dominio)):
        recusar_repeticao(dominio)
    sufixo = dominio.split(".", 1)[1]
    nome = dominio.split(".", 1)[0]
    estado, achados = chamar("POST", "/api/domains/v1/availability", {"domain": nome, "tlds": [sufixo]})
    achado = next((a for a in achados or [] if a.get("domain") == dominio), {})
    if estado != 200 or not achado.get("is_available") or achado.get("is_premium"):
        parar(2, "%s is not available as a regular registration (%s)" % (dominio, achado.get("restriction") or estado))
    preco = preco_ao_vivo(dominio)
    primeiro, renovacao_anual = dinheiro(preco["first_period_price"]), dinheiro(preco["price"])
    precos = "%s %.2f first year, %s %.2f per year to renew (without VAT)" % (preco["currency"], primeiro, preco["currency"], renovacao_anual)
    print("available: " + precos)
    if confirmado is None or numero(confirmado) != primeiro:
        parar(4, "tell the owner both prices, %s, wait for the owner's yes, then rerun with --confirm-price %.2f" % (precos, primeiro))
    conferir_conta(dominio)
    ajustar(dominio, enviar_compra(dominio, preco).get("subscription_id"))


def conflitos(zona):
    return ["%s %s %s" % (z["name"], z["type"], r["content"]) for z in zona if z["name"] in ("@", "www") and z["type"] in ("AAAA", "ALIAS", "CNAME") for r in z["records"]]


def apontar(dominio, ip):
    outros = conflitos(ler("/api/dns/v1/zones/" + dominio))
    if outros:
        parar(7, "DNS not changed: these records conflict with the A records and send visitors elsewhere: %s. Remove them in hPanel (DNS zone) and rerun" % "; ".join(outros))
    registros = [{"name": nome, "type": "A", "ttl": 300, "records": [{"content": ip}]} for nome in ("@", "www")]
    estado, _ = chamar("PUT", "/api/dns/v1/zones/" + dominio, {"overwrite": True, "zone": registros})
    if estado != 200:
        parar(7, "DNS update answered %s" % estado)
    pontos = {z["name"]: [r["content"] for r in z["records"]] for z in ler("/api/dns/v1/zones/" + dominio) if z.get("type") == "A"}
    if any(pontos.get(nome) != [ip] for nome in ("@", "www")):
        parar(7, "A records read back differ from %s: %s" % (ip, json.dumps(pontos)))
    print("dns: @ and www -> %s (other records untouched)" % ip)


def main(a):
    if len(a) < 2 or a[0] not in ("buy", "status", "dns"):
        sys.exit(USO)
    try:
        dominio = check_domain(a[1])
    except ValueError as erro:
        parar(2, erro)
    if a[0] == "buy":
        comprar(dominio, a[3] if len(a) > 3 and a[2] == "--confirm-price" else None)
    elif a[0] == "dns" and len(a) == 3:
        apontar(dominio, a[2])
    elif a[0] == "status":
        print(json.dumps(next((d for d in ler("/api/domains/v1/portfolio") if d.get("domain") == dominio), None)))
        ajustar(dominio)
    else:
        sys.exit(USO)


if __name__ == "__main__":
    main(sys.argv[1:])
