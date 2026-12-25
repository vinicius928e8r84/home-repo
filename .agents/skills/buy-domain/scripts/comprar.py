#!/usr/bin/env python3
import argparse, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from decimal import ROUND_UP, Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cambio  # noqa: E402
import cloudflare_compra as cloudflare  # noqa: E402
import hostinger  # noqa: E402
import vps_site  # noqa: E402
from domain_name import check_domain  # noqa: E402

LIMITE = Decimal(60)
ACIMA_DO_LIMITE = 12
ESPERA = float(os.environ.get("COMPRAR_ESPERA", "3"))
INICIO = time.monotonic()

USO = """Compra um domínio e põe o site no ar, sem perguntas:
preço nos dois fornecedores, limite de R$60 no primeiro ano, no máximo uma compra, renovação desligada, DNS, HTTPS e site.
Rodar de novo é seguro: o que já foi feito não se repete.
Saídas: 0 no ar; 2 nome inválido ou indisponível; 4 o preço mudou; 7 um passo falhou; 8 falta cartão ou dados do dono na Hostinger;
9 já houve um pedido de compra sem resultado conhecido; 10 certificado; 11 o fornecedor não respondeu; 12 acima de R$60."""


def dizer(passo, texto):
    print("[%5.1fs] %s: %s" % (time.monotonic() - INICIO, passo, texto), flush=True)


def tirar_estacionamento(dominio):
    caminho = "/api/dns/v1/zones/" + dominio
    filtros = [{"name": z["name"], "type": z["type"]} for z in hostinger.ler(caminho) if z["name"] in ("@", "www") and z["type"] in ("AAAA", "ALIAS", "CNAME")]
    if filtros:
        hostinger.chamar("DELETE", caminho, {"filters": filtros})


class Hostinger:
    ja_e_nosso = staticmethod(hostinger.no_portfolio)

    @staticmethod
    def preco(dominio):
        hostinger.conferir_disponivel(dominio)
        achado = hostinger.preco_ao_vivo(dominio)
        return hostinger.dinheiro(achado["first_period_price"]), achado["currency"], hostinger.dinheiro(achado["price"])

    @staticmethod
    def comprar(dominio, valor):
        hostinger.comprar(dominio, str(valor))

    @staticmethod
    def apontar(dominio, ip, novo):
        with hostinger.momento(hostinger.dns_incerto, dominio, ip):
            if novo:
                tirar_estacionamento(dominio)
            hostinger.apontar(dominio, ip)


FORNECEDORES = {"hostinger": Hostinger, "cloudflare": cloudflare}


def cotar(nome, dominio):
    fornecedor = FORNECEDORES[nome]
    try:
        if fornecedor.ja_e_nosso(dominio):
            return nome, True, None
        valor, moeda, renovacao = fornecedor.preco(dominio)
        return nome, False, (cambio.em_reais(valor, moeda), valor, moeda, renovacao)
    except hostinger.Parada as parada:
        return nome, parada.codigo, str(parada)
    except (Exception, SystemExit) as erro:
        return nome, 11, "sem resposta que eu entenda (%s: %s)" % (type(erro).__name__, erro)


def mostrar(nome, situacao, dados):
    if situacao is True:
        dizer(nome, "o domínio já é nosso, sem compra")
    elif situacao is False:
        reais, valor, moeda, renovacao = dados
        dizer(nome, "R$%s no primeiro ano (%s %s sem imposto; renovação %s %s)" % (reais.quantize(Decimal("0.01"), ROUND_UP), moeda, valor, moeda, renovacao))
    else:
        dizer(nome, "fora: " + dados)


def escolher(dominio, nomes):
    with ThreadPoolExecutor() as juntos:
        cotacoes = list(juntos.map(lambda nome: cotar(nome, dominio), nomes))
    for cotacao in cotacoes:
        mostrar(*cotacao)
    nossos = [c for c in cotacoes if c[1] is True]
    if nossos:
        return nossos[0][0], None
    if os.path.lexists(hostinger.arquivo_da_trava(dominio)):
        hostinger.parar(9, "já houve um pedido de compra de %s sem resultado conhecido. Nada foi enviado agora.\nOlhe as contas da Hostinger e da Cloudflare e a fatura do cartão. Só se não houver pedido nem cobrança, apague %s e rode de novo." % (dominio, hostinger.arquivo_da_trava(dominio)))
    precos = [(dados[0], nome, dados[1]) for nome, situacao, dados in cotacoes if situacao is False]
    if not precos:
        hostinger.parar(max(c[1] for c in cotacoes), "nenhum fornecedor vende %s agora. Nada foi comprado." % dominio)
    reais, nome, valor = min(precos)
    if reais > LIMITE:
        hostinger.parar(ACIMA_DO_LIMITE, "o mais barato passa de R$%s. Nada foi comprado." % LIMITE)
    return nome, valor


def esperar_dns(dominio, ip):
    for _ in range(100):
        if vps_site.aponta_para_ca(dominio):
            return
        time.sleep(ESPERA)
    hostinger.parar(3, "o DNS ainda não chegou a %s. O domínio está comprado; rode o mesmo comando daqui a pouco." % ip)


def publicar(dominio, ip, pasta):
    extra = ["--site-dir", pasta] if pasta else []
    feito = subprocess.run([sys.executable, "-I", os.path.join(HERE, "vps_site.py"), dominio, *extra], capture_output=True, text=True, env=dict(os.environ, BUY_IP=ip))
    for linha in (feito.stdout + feito.stderr).splitlines():
        dizer("site", linha)
    if feito.returncode:
        hostinger.parar(feito.returncode, "o domínio está comprado, mas o site não subiu; o motivo está acima.")


def tudo(opcoes):
    try:
        dominio = check_domain(opcoes.dominio)
    except ValueError as erro:
        hostinger.parar(2, erro)
    if opcoes.pasta and not os.path.isdir(opcoes.pasta):
        hostinger.parar(7, "a pasta %s não existe. Nada foi comprado." % opcoes.pasta)
    ip = None
    if not opcoes.so_preco:
        ip = vps_site.ip_desta_vps()
        vps_site.enderecos_do_nginx()
    nome, valor = escolher(dominio, [opcoes.fornecedor] if opcoes.fornecedor else list(FORNECEDORES))
    if opcoes.so_preco:
        return
    fornecedor = FORNECEDORES[nome]
    fornecedor.comprar(dominio, valor)
    dizer("compra", "%s é nosso na %s, renovação desligada" % (dominio, nome))
    fornecedor.apontar(dominio, ip, valor is not None)
    dizer("dns", "%s e www apontam para %s" % (dominio, ip))
    esperar_dns(dominio, ip)
    publicar(dominio, ip, opcoes.pasta)
    dizer("pronto", "https://%s/ no ar" % dominio)


def main():
    leitor = argparse.ArgumentParser(description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    leitor.add_argument("dominio")
    leitor.add_argument("--pasta", help="pasta com o site; sem ela sobe uma página provisória")
    leitor.add_argument("--fornecedor", choices=FORNECEDORES, help="sem isto, o mais barato dos dois")
    leitor.add_argument("--so-preco", action="store_true", help="mostra os preços e não compra")
    try:
        tudo(leitor.parse_args())
    except hostinger.Parada as parada:
        dizer("PAROU %d" % parada.codigo, str(parada))
        if parada.situacao:
            print(parada.situacao)
        sys.exit(parada.codigo)


if __name__ == "__main__":
    main()
