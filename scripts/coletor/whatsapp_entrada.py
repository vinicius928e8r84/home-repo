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


def coletar(pasta):
    lista, eus = marcadas(pasta), set(linhas(pasta / "eu.txt"))
    fuso = ZoneInfo(linhas(pasta / "fuso.txt")[0])
    conhecidos = set(linhas(pasta / "terceiros.txt"))
    nomes = set()
    for caminho in sorted((pasta / "entrada/whatsapp").iterdir()):
        if caminho.stem not in lista:
            continue
        conversa, intima = lista[caminho.stem]
        mensagens = whatsapp.ler_exportacao(whatsapp.abrir(caminho))
        if not eus & {mensagem["autor"] for mensagem in mensagens}:
            raise ValueError("uma conversa não tem nenhuma mensagem do dono: confira eu.txt")
        nomes |= _nomes(mensagens, eus)
        for registro in whatsapp.registros(conversa, mensagens, eus, fuso):
            yield {**registro, "intima": True} if intima else registro
    if nomes - conhecidos:
        guarda.trocar(pasta / "terceiros.txt", "\n".join(sorted(conhecidos | nomes)) + "\n")
