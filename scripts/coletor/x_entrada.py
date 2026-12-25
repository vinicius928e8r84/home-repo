import argparse
import html
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urljoin, urlsplit

from scripts.coletor import guarda, x_conta

ENDERECO = x_conta.ARQUIVO.with_name("endereco.txt")
TETO_DO_FORMULARIO = 4096
PEDIDOS_ABERTOS = 5
PRAZO_DA_CONEXAO = 10
MINUTOS_ABERTA = 60
CABECALHOS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
    "Content-Type": "text/html; charset=utf-8",
}
MOLDE = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Conectar o X</title>
<style>:root{{color-scheme:light dark}}body{{font:17px/1.5 system-ui;max-width:34rem;margin:0 auto;padding:24px}}
input,button{{font:inherit;width:100%;box-sizing:border-box;padding:12px;margin:4px 0 16px}}</style>{corpo}</html>"""
FORMULARIO = """<h1>Conectar o X</h1><p>Cole os dois códigos da tela “Keys and tokens”. Eles ficam só na VPS.</p>
<form method="post" action="/entrar"><input type="hidden" name="codigo" value="{codigo}">
<label>Client ID<input name="client_id" required autocomplete="off"></label>
<label>Client Secret<input name="client_secret" type="password" required autocomplete="off"></label>
<button>Continuar no X</button></form>"""
CONFIRMAR = """<h1>É a sua conta?</h1><p>O X respondeu com a conta <b>@{nome}</b>. {promessa}</p>
<form method="post" action="/confirmar"><input type="hidden" name="codigo" value="{codigo}">
<button name="resposta" value="sim">Sim, é a minha</button><button name="resposta" value="nao">Não é a minha</button></form>"""
DE_NOVO = "<h1>Não deu certo</h1><p>{motivo} <a href='/{codigo}'>Tentar de novo</a></p>"
SEM_PEDIDO = 400, "<h1>Não deu certo</h1><p>Este endereço não vale mais. Volte ao endereço que você recebeu.</p>"
NAO_ACHADA = 404, "<h1>Página não encontrada</h1>"


def _codigo():
    return secrets.token_urlsafe(24)


def _igual(recebido, certo):
    return bool(certo) and secrets.compare_digest(recebido.encode(), certo.encode())


class Entrada:
    pedir = staticmethod(x_conta.pedido_de_login)
    promessa = "O coletor só vai ler essa conta."

    def __init__(self, volta, concluir=x_conta.concluir_login, salvar=x_conta.salvar):
        self.volta = volta
        self.concluir = concluir
        self.salvar = salvar
        self.codigo = _codigo()
        self.pedidos = {}
        self.conta = None
        self.pronto = False
        self.uma_por_vez = threading.Lock()

    def endereco(self):
        return urljoin(self.volta, f"/{self.codigo}")

    def abrir(self, caminho, campos):
        if caminho == urlsplit(self.volta).path:
            return self._voltar(campos)
        if _igual(caminho[1:], self.codigo):
            return 200, FORMULARIO.format(codigo=self.codigo)
        return NAO_ACHADA

    def enviar(self, caminho, campos):
        acoes = {"/entrar": self._comecar, "/confirmar": self._confirmar}
        certo = {"/entrar": self.codigo, "/confirmar": self.conta and self.conta["codigo"]}.get(caminho)
        if not _igual(campos.get("codigo", ""), certo):
            return SEM_PEDIDO
        return acoes[caminho](campos)

    def _comecar(self, campos):
        codigos = {nome: campos.get(nome, "").strip() for nome in ("client_id", "client_secret")}
        if not all(codigos.values()):
            return 400, DE_NOVO.format(motivo="Faltou um código.", codigo=self.codigo)
        destino, pedido = self.pedir(codigos, self.volta)
        self.pedidos[pedido["estado"]] = pedido
        for antigo in list(self.pedidos)[:-PEDIDOS_ABERTOS]:
            del self.pedidos[antigo]
        return 303, destino

    def _voltar(self, campos):
        estado = campos.get("state", "")
        if self.conta and _igual(estado, self.conta["estado"]):
            return self._perguntar()
        pedido = self.pedidos.pop(estado, None)
        if not pedido:
            return SEM_PEDIDO
        if not campos.get("code"):
            return 400, DE_NOVO.format(motivo="O X não confirmou.", codigo=self.codigo)
        try:
            dados, nome = self.concluir(pedido, campos["code"])
        except (OSError, KeyError, ValueError, RuntimeError):
            motivo = "O X recusou. Confira os dois códigos e se o crédito já foi comprado."
            return 502, DE_NOVO.format(motivo=motivo, codigo=self.codigo)
        self.codigo, self.pedidos = None, {}
        self.conta = {"dados": dados, "nome": nome, "estado": estado, "codigo": _codigo()}
        return self._perguntar()

    def _perguntar(self):
        return 200, CONFIRMAR.format(nome=html.escape(self.conta["nome"]), promessa=self.promessa, codigo=self.conta["codigo"])

    def _confirmar(self, campos):
        conta, self.conta = self.conta, None
        if campos.get("resposta") != "sim":
            self.codigo = _codigo()
            return 200, DE_NOVO.format(motivo="Nada foi guardado. Entre no X com a sua conta.", codigo=self.codigo)
        self.salvar(conta["dados"])
        self.pronto = True
        return 200, f"<h1>Pronto</h1><p>Conectado como @{html.escape(conta['nome'])}. Pode fechar esta página.</p>"


def _campos(texto):
    return {nome: valores[0] for nome, valores in parse_qs(texto).items()}


class Atendente(BaseHTTPRequestHandler):
    timeout = PRAZO_DA_CONEXAO

    def _responder(self, codigo, corpo):
        self.send_response(codigo)
        for nome, valor in CABECALHOS.items():
            self.send_header(nome, valor)
        if codigo == 303:
            self.send_header("Location", corpo)
            corpo = ""
        self.end_headers()
        self.wfile.write(MOLDE.format(corpo=corpo).encode())

    def _atender(self, acao, caminho, campos):
        with self.server.entrada.uma_por_vez:
            resposta = acao(caminho, campos)
        self._responder(*resposta)
        if self.server.entrada.pronto:
            threading.Thread(target=self.server.shutdown).start()

    def do_GET(self):
        partes = urlsplit(self.path)
        self._atender(self.server.entrada.abrir, partes.path, _campos(partes.query))

    def do_POST(self):
        tamanho = self.headers.get("Content-Length", "")
        if not tamanho.isdecimal() or int(tamanho) > TETO_DO_FORMULARIO:
            return self._responder(413, "<h1>Formulário grande demais</h1>")
        texto = self.rfile.read(int(tamanho)).decode("utf-8", "replace")
        self._atender(self.server.entrada.enviar, self.path, _campos(texto))

    def log_message(self, *_):
        pass


class Pagina(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, *_):
        pass


def servidor(entrada, porta):
    novo = Pagina(("127.0.0.1", porta), Atendente)
    novo.entrada = entrada
    return novo


def ficar_aberta(pagina, segundos):
    prazo = threading.Timer(segundos, pagina.shutdown)
    prazo.daemon = True
    prazo.start()
    try:
        pagina.serve_forever()
    finally:
        prazo.cancel()


def main(argumentos=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor.x_entrada")
    analisador.add_argument("--volta", required=True, help="endereço https cadastrado no X, com o caminho")
    analisador.add_argument("--porta", type=int, default=4396)
    analisador.add_argument("--minutos", type=int, default=MINUTOS_ABERTA, help="fecha sozinha depois desse prazo")
    opcoes = analisador.parse_args(argumentos)
    return atender(Entrada(opcoes.volta), opcoes.porta, opcoes.minutos, ENDERECO)


def atender(entrada, porta, minutos, endereco):
    with servidor(entrada, porta) as pagina:
        guarda.trocar(endereco, entrada.endereco() + "\n")
        print(f"endereço de uso único em {endereco}; fecha em {minutos} minutos", flush=True)
        try:
            ficar_aberta(pagina, minutos * 60)
        finally:
            endereco.unlink(missing_ok=True)
    print("X conectado" if entrada.pronto else "fechou sem conectar")
    return 0 if entrada.pronto else 1


if __name__ == "__main__":
    sys.exit(main())
