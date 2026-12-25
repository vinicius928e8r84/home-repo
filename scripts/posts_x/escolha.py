from scripts.coletor import guarda
from scripts.posts_x import agente, fila, marcar, revisar, toque

CAMINHOS = ("api", "site", "pc", "mao")
SEM_AGENTE = agente.SEM_INSTALAR
NOMES = {
    "api": "API",
    "site": "Robô",
    "pc": "Agente",
    "mao": "À mão",
}
PROVADO = "PROVADO-site"
PROVAS = {"texto", "imagem", "thread"}
SEM_PROVA = "ainda não ligado"
SEM_CONTA = "falta você entrar no X em Conectar"
SEM_SESSAO = "falta entrar na conta dentro do robô"


def _provado(pasta):
    try:
        return set((pasta / PROVADO).read_text(encoding="utf-8").split()) >= PROVAS
    except (OSError, UnicodeDecodeError):
        return False


def _motivo(pasta, caminho):
    if caminho == "mao":
        return ""
    if caminho == "pc" and not agente.visto(pasta):
        return SEM_AGENTE
    if toque._parado(pasta, caminho):
        return f"parado: {toque._parado(pasta, caminho)}"
    if caminho == "pc":
        return "" if toque.pronto("api") else SEM_CONTA
    if caminho == "site" and not _provado(pasta):
        return SEM_PROVA
    if toque.pronto(caminho):
        return ""
    return SEM_CONTA if caminho == "api" or not toque.pronto("api") else SEM_SESSAO


def barrar(pasta, pedido):
    if pedido.get("caminho") in CAMINHOS and _motivo(pasta, pedido["caminho"]):
        raise revisar.Recusa(f"esse caminho não está pronto: {_motivo(pasta, pedido['caminho'])}")


def lista(pasta):
    itens = []
    for caminho in CAMINHOS:
        motivo = _motivo(pasta, caminho)
        item = {"id": caminho, "nome": NOMES[caminho], "pronto": not motivo, "motivo": motivo}
        aviso = toque.RISCO if caminho in ("site", "pc") else ""
        itens.append(item | {"agenda": caminho != "mao", "aviso": aviso})
    return itens


def padrao(estado):
    return estado.get("padrao_do_dono", "")


def do_post(estado, numero):
    ficha, item = marcar.agenda_de(estado, numero), marcar.da_revisao(estado, numero)
    if ficha and ficha["estado"] in ("marcado", "enviando", "duvida", "publicado"):
        return item.get("caminho") or estado.get("caminho_padrao", "api")
    return estado.get("escolhas", {}).get(numero) or padrao(estado)


def guardar(pasta, pedido):
    caminho, numero = pedido.get("caminho"), pedido.get("id")
    if caminho not in CAMINHOS:
        raise revisar.Recusa("não conheço esse caminho")
    if _motivo(pasta, caminho):
        raise revisar.Recusa(f"esse caminho não está pronto: {_motivo(pasta, caminho)}")
    if numero:
        revisar._achar(revisar.ler(pasta), numero)
    with guarda.tranca(pasta):
        estado = fila.ler(pasta)
        if numero:
            estado["escolhas"] = estado.get("escolhas", {}) | {numero: caminho}
        if pedido.get("lembrar") is True or not numero:
            estado["padrao_do_dono"] = caminho
        fila.gravar(estado, pasta)
    return {}, None
