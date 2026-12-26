from scripts.coletor import guarda
from scripts.posts_x import fila, marcar, midia, revisar, robo_pc, toque

CAMINHOS = ("api", "site", "pc", "mao")
NOMES = {
    "api": "API",
    "site": "Robô",
    "pc": "Agente",
    "mao": "À mão",
}
SEM_AGENTE = "ainda não ligado"
SEM_PROVA = "ainda não ligado"
SEM_CONTA = "falta você entrar no X em Conectar"


def _motivo(pasta, caminho):
    if caminho == "mao":
        return ""
    if caminho == "pc":
        return SEM_AGENTE
    if toque._parado(pasta, caminho):
        return f"parado: {toque._parado(pasta, caminho)}"
    if caminho == "site":
        return "" if robo_pc.instalado(pasta) else SEM_PROVA
    return "" if toque.pronto(caminho) else SEM_CONTA


def barrar(pasta, pedido):
    if pedido.get("caminho") in CAMINHOS and _motivo(pasta, pedido["caminho"]):
        raise revisar.Recusa(f"esse caminho não está pronto: {_motivo(pasta, pedido['caminho'])}")


def impede(pasta, post):
    if midia.eh_artigo(post):
        return midia.POR_CAMINHO
    motivo = robo_pc.sem_video(pasta, post["versoes"][-1])
    return {"site": motivo} if motivo else {}


def lista(pasta):
    itens = []
    for caminho in CAMINHOS:
        motivo = _motivo(pasta, caminho)
        item = {"id": caminho, "nome": NOMES[caminho], "pronto": not motivo, "motivo": motivo}
        itens.append(item | {"agenda": caminho in ("api", "site", "pc"), "aviso": toque.RISCO if caminho == "site" else ""})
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
