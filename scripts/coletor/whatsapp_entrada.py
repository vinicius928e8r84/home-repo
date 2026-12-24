import re
from zoneinfo import ZoneInfo

from scripts.coletor import guarda, whatsapp
from scripts.coletor.filtro import dobrar
from scripts.coletor.whatsapp_lista import Lista, linhas

NOME_MINIMO = 3
COPIA = re.compile(r"\s*\(\d+\)$")
COMUNS = frozenset(
    "minha minhas meu meus nossa nosso seu sua vida amor mor bem casa familia mae pai tio tia avo irmao irma primo prima filho filha"
    " amigo amiga amigos mano mana cara chefe patrao vizinho vizinha cliente contato novo nova velho velha grande bom boa"
    " dr dra doutor doutora sr sra dona dono seo prof professor professora pastor padre coach mestre personal"
    " loja oficina mercado farmacia escola academia trabalho grupo turma time equipe suporte atendimento vendas"
    " para com sem dos das uma mais tudo todos hoje deus meta empresa".split()
)


def _arquivos(pasta):
    return sorted((pasta / "entrada/whatsapp").iterdir())


def fora_da_lista(pasta):
    lista = Lista(pasta / "conversas.txt")
    fora = [caminho.stem for caminho in _arquivos(pasta) if lista.conversa_do(caminho.stem) is None]
    copias = sum(lista.conversa_do(COPIA.sub("", nome)) is not None for nome in fora)
    aviso = f"; {copias} têm “(1)” no nome e parecem cópia de uma conversa da lista" if copias else ""
    return f"{len(fora)} arquivos fora da lista, não lidos{aviso}"


def _que_identificam(autor):
    palavras = autor.split()
    proprias = [palavra for palavra in palavras if dobrar(palavra) not in COMUNS and any(map(str.isalpha, palavra))]
    return {autor, proprias[0]} if proprias else set()


def _nomes(mensagens, eus):
    autores = {mensagem["autor"] for mensagem in mensagens} - eus - {""}
    return {nome for autor in autores for nome in _que_identificam(autor) if len(nome) >= NOME_MINIMO}


def _ler(pasta, caminho):
    eus = set(linhas(pasta / "eu.txt"))
    mensagens = whatsapp.ler_exportacao(whatsapp.abrir(caminho))
    if not eus & {mensagem["autor"] for mensagem in mensagens}:
        raise RuntimeError("uma conversa não tem nenhuma mensagem do dono: confira eu.txt")
    return mensagens, eus


def _fuso(pasta):
    return ZoneInfo(linhas(pasta / "fuso.txt")[0])


def pacotes(pasta):
    if not (pasta / "entrada/whatsapp").exists():
        return []
    lista = Lista(pasta / "conversas.txt")
    quais = [caminho for caminho in _arquivos(pasta) if caminho.suffix == ".zip" and lista.pode_ler(caminho.stem)]
    return [(caminho, lista.conversa_do(caminho.stem)) for caminho in quais]


def audios(pasta, caminho, conversa):
    mensagens, eus = _ler(pasta, caminho)
    faladas = [mensagem for mensagem in mensagens if mensagem["tipo"] != "sistema"]
    registros = whatsapp.registros(conversa, faladas, eus, _fuso(pasta))
    return [(mensagem["anexo"], registro) for mensagem, registro in zip(faladas, registros) if mensagem["anexo"]]


def _da_conversa(pasta, caminho, conversa):
    fuso = _fuso(pasta)
    mensagens, eus = _ler(pasta, caminho)
    conhecidos = set(linhas(pasta / "terceiros.txt"))
    nomes = _nomes(mensagens, eus)
    if nomes - conhecidos:
        guarda.trocar(pasta / "terceiros.txt", "\n".join(sorted(conhecidos | nomes)) + "\n")
    yield from whatsapp.registros(conversa, mensagens, eus, fuso)


def partes(pasta):
    lista = Lista(pasta / "conversas.txt")
    return [
        _da_conversa(pasta, caminho, lista.conversa_do(caminho.stem))
        for caminho in _arquivos(pasta)
        if lista.pode_ler(caminho.stem)
    ]


def apagar_guardadas(pasta):
    lista = Lista(pasta / "conversas.txt")
    guardados = {registro["id"] for registro in guarda.ler(pasta / "bruto/whatsapp.jsonl")}
    apagadas = 0
    for caminho in _arquivos(pasta) if (pasta / "entrada/whatsapp").exists() else []:
        if not lista.pode_ler(caminho.stem):
            continue
        try:
            lidos = {registro["id"] for registro in _da_conversa(pasta, caminho, lista.conversa_do(caminho.stem))}
        except (RuntimeError, OSError, ValueError):
            continue
        if lidos <= guardados and whatsapp.so_tem_texto(caminho):
            caminho.unlink()
            apagadas += 1
    return apagadas
