import html
import json

from scripts.coletor import guarda, x_conta, x_entrada
from scripts.posts_x import conta

APP_DO_LEITOR = x_conta.ARQUIVO
BOTAO = """<h1>Conectar o X para postar</h1>
<p><b>O que é:</b> a página que dá ao robô o direito de publicar como @fromvinicius.</p>
<p><b>O que você decide:</b> se entra no X agora para dar essa permissão, e conectar não posta nada.</p>
<p><b>Pode deixar comigo:</b> aqui eu espero o seu sim.</p>
<p>{estado}</p>
<p>Antes do botão, em console.x.com, no app que já lê o X, acrescente em Callback URLs este endereço exato e salve:</p>
<p style="overflow-wrap:anywhere"><code>{volta}</code></p>
<p>Entrar no X: você autoriza e volta com "Conectado como @fromvinicius", e isso não liga nem desliga o envio automático. {promessa}</p>
<form method="post" action="/conectar"><button>Entrar no X</button></form></body>"""
ERRO = "<h1>Não deu certo</h1><p>{motivo}</p><p><a href='/conectar'>Tentar de novo</a></p>"
PRONTO = "<h1>Conectado como @{nome}</h1><p>Nada foi postado. Conectar não liga nem desliga o envio automático.</p>"


def conectado(arquivo=conta.ARQUIVO):
    return conta.ARROBA if arquivo.exists() else None


class Conexao:
    def __init__(self, volta, arquivo=conta.ARQUIVO, app=APP_DO_LEITOR, chamar=x_conta.http):
        self.volta, self.arquivo, self.app, self.chamar = volta, arquivo, app, chamar
        self.pedidos = {}

    def pagina(self):
        estado = f"Conectado como @{conta.ARROBA}." if conectado(self.arquivo) else "Ainda não está conectado."
        return 200, BOTAO.format(estado=estado, promessa=conta.PROMESSA, volta=html.escape(self.volta))

    def comecar(self):
        try:
            guardado = json.loads(self.app.read_text(encoding="utf-8"))
            codigos = {nome: guardado[nome] for nome in ("client_id", "client_secret")}
        except (OSError, KeyError, ValueError):
            return 500, ERRO.format(motivo="Não achei o app do X na VPS.")
        destino, pedido = x_conta.pedido_de_login(codigos, self.volta, escopos=conta.ESCOPOS)
        self.pedidos[pedido["estado"]] = pedido
        for antigo in list(self.pedidos)[: -x_entrada.PEDIDOS_ABERTOS]:
            del self.pedidos[antigo]
        return 303, destino

    def voltar(self, campos):
        pedido = self.pedidos.pop(campos.get("state", ""), None)
        if not pedido or not campos.get("code"):
            return 400, ERRO.format(motivo="O X não confirmou ou o pedido venceu.")
        try:
            dados, nome = x_conta.concluir_login(pedido, campos["code"], self.chamar)
        except (OSError, KeyError, ValueError, RuntimeError):
            return 502, ERRO.format(motivo="O X recusou o login. Confira a lista do console.")
        if nome.lower() != conta.ARROBA:
            motivo = f"Você entrou como @{html.escape(nome)}. Só aceito @{conta.ARROBA}. Nada foi guardado."
            return 403, ERRO.format(motivo=motivo)
        guarda.pasta_privada(self.arquivo.parent)
        x_conta.salvar(dados, self.arquivo)
        return 200, PRONTO.format(nome=conta.ARROBA)
