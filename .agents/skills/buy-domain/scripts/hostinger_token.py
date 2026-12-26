#!/usr/bin/env python3
import getpass, json, os, sys, urllib.error, urllib.request

ENV = os.path.expanduser(os.environ.get("HOSTINGER_ENV", "~/.config/firstmate-secrets/hostinger.env"))
BASE = os.environ.get("HOSTINGER_API_BASE", "https://developers.hostinger.com")

USO = """Saves the Hostinger API token without showing it, then proves it with read-only calls.

  python3 -I hostinger_token.py

Create the token in hPanel: https://hpanel.hostinger.com/profile/api (hPanel > API).
Paste it when asked (nothing appears on screen). It is saved to ~/.config/firstmate-secrets/hostinger.env, mode 600,
only after a read-only call accepts it. It is never printed.
"""


def ler(token, caminho):
    pedido = urllib.request.Request(BASE + caminho, headers={"Authorization": "Bearer " + token, "Accept": "application/json", "User-Agent": "buy-domain/1"})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            return resposta.status, json.load(resposta)
    except urllib.error.HTTPError as erro:
        return erro.code, None


def quantos(corpo):
    lista = corpo.get("data", []) if isinstance(corpo, dict) else corpo
    return len(lista) if isinstance(lista, list) else 0


def gravar(token):
    os.makedirs(os.path.dirname(ENV), mode=0o700, exist_ok=True)
    temporario = ENV + ".novo"
    descritor = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descritor, "w") as arquivo:
        arquivo.write("HOSTINGER_API_TOKEN=" + token + "\n")
    os.replace(temporario, ENV)


def main():
    if "-h" in sys.argv or "--help" in sys.argv:
        print(USO)
        return 0
    if not sys.stdin.isatty():
        print("Run this in a terminal: the token is typed hidden, not piped.")
        return 2
    token = getpass.getpass("Hostinger API token (hidden): ").strip()
    if not token:
        print("Empty token, nothing saved.")
        return 2
    try:
        estado, pagamentos = ler(token, "/api/billing/v1/payment-methods")
        _, perfis = ler(token, "/api/domains/v1/whois")
    except OSError as erro:
        print("No answer from Hostinger (" + type(erro).__name__ + "), nothing saved.")
        return 2
    if estado != 200:
        print("Hostinger refused the token (HTTP %d), nothing saved. Create a new one at hPanel > API." % estado)
        return 1
    gravar(token)
    print("Token accepted and saved to %s (mode 600)." % ENV)
    print("Payment methods on the account: %d" % quantos(pagamentos))
    print("WHOIS profiles on the account: %d" % quantos(perfis))
    return 0


if __name__ == "__main__":
    sys.exit(main())
