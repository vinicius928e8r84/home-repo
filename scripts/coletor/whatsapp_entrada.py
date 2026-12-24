from itertools import chain
from zoneinfo import ZoneInfo

from scripts.coletor import guarda, whatsapp

NOME_MINIMO = 3


def linhas(caminho):
    if not caminho.exists():
        return []
    return [linha.strip() for linha in caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]


def marcadas(pasta):
    lista = {}
    for linha in linhas(pasta / "conversas.txt"):
        arquivo, _, resto = linha.partition("=")
        conversa, _, marca = resto.partition("|")
        lista[arquivo.strip()] = (conversa.strip(), marca.strip() == "intima")
    return lista


def fora_da_lista(pasta):
    lista = marcadas(pasta)
    return sum(caminho.stem not in lista for caminho in (pasta / "entrada/whatsapp").iterdir())


def _nomes(mensagens, eus):
    autores = {mensagem["autor"] for mensagem in mensagens} - eus - {""}
    primeiros = {autor.split()[0] for autor in autores}
    return {nome for nome in autores | primeiros if len(nome) >= NOME_MINIMO and any(map(str.isalpha, nome))}


def _da_conversa(pasta, caminho, conversa, intima):
    eus = set(linhas(pasta / "eu.txt"))
    fuso = ZoneInfo(linhas(pasta / "fuso.txt")[0])
    mensagens = whatsapp.ler_exportacao(whatsapp.abrir(caminho))
    if not eus & {mensagem["autor"] for mensagem in mensagens}:
        raise RuntimeError("uma conversa não tem nenhuma mensagem do dono: confira eu.txt")
    conhecidos = set(linhas(pasta / "terceiros.txt"))
    nomes = _nomes(mensagens, eus)
    if nomes - conhecidos:
        guarda.trocar(pasta / "terceiros.txt", "\n".join(sorted(conhecidos | nomes)) + "\n")
    for registro in whatsapp.registros(conversa, mensagens, eus, fuso):
        yield {**registro, "intima": True} if intima else registro


def partes(pasta):
    lista = marcadas(pasta)
    arquivos = sorted((pasta / "entrada/whatsapp").iterdir())
    return [_da_conversa(pasta, caminho, *lista[caminho.stem]) for caminho in arquivos if caminho.stem in lista]


def coletar(pasta):
    return chain.from_iterable(partes(pasta))
