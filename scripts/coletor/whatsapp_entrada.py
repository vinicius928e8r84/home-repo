import json
import re
from collections import defaultdict
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from scripts.coletor import guarda, whatsapp
from scripts.coletor.filtro import dobrar
from scripts.coletor.whatsapp_lista import Lista, linhas

NOME_MINIMO = 3
VOCE = frozenset(("voce", "you", "вы", "tu"))
BRUTO = "bruto/whatsapp.jsonl"
COPIA = re.compile(r"\s*\(\d+\)$")
COMUNS = frozenset(
    "minha minhas meu meus nossa nosso seu sua vida amor mor bem casa familia mae pai tio tia avo irmao irma primo prima filho filha"
    " amigo amiga amigos mano mana cara chefe patrao vizinho vizinha cliente contato novo nova velho velha grande bom boa"
    " dr dra doutor doutora sr sra dona dono seo prof professor professora pastor padre coach mestre personal"
    " loja oficina mercado farmacia escola academia trabalho grupo turma time equipe suporte atendimento vendas"
    " para com sem dos das uma mais tudo todos hoje deus meta empresa".split()
)


def _arquivos(pasta):
    return sorted((pasta / "entrada/whatsapp").iterdir(), key=lambda caminho: (whatsapp.do_computador(caminho), caminho))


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


def _guardados(pasta):
    por_conversa = defaultdict(list)
    for registro in guarda.ler(pasta / BRUTO):
        por_conversa[registro["conversa"]].append(registro)
    return por_conversa


def _ler(pasta, caminho, guardados):
    eus = set(linhas(pasta / "eu.txt"))
    mensagens, do_computador = whatsapp.ler_arquivo(caminho), whatsapp.do_computador(caminho)
    autores = {mensagem["autor"] for mensagem in mensagens}
    if do_computador:
        eus |= {autor for autor in autores if dobrar(autor) in VOCE}
    if eus & autores:
        return mensagens, eus
    if do_computador and any(registro["autor"] == "eu" for registro in guardados):
        return mensagens, eus
    raise RuntimeError("uma conversa não tem nenhuma mensagem do dono: confira eu.txt")


def _fuso(pasta):
    return ZoneInfo(linhas(pasta / "fuso.txt")[0])


def pacotes(pasta):
    if not (pasta / "entrada/whatsapp").exists():
        return []
    lista = Lista(pasta / "conversas.txt")
    quais = [caminho for caminho in _arquivos(pasta) if caminho.suffix == ".zip" and lista.pode_ler(caminho.stem)]
    return [(caminho, lista.conversa_do(caminho.stem)) for caminho in quais]


def audios(pasta, caminho, conversa):
    guardados = _guardados(pasta)[whatsapp.codigo(conversa)]
    mensagens, eus = _ler(pasta, caminho, guardados)
    faladas = [mensagem for mensagem in mensagens if mensagem["tipo"] != "sistema"]
    pares = whatsapp.casar(whatsapp.registros(conversa, faladas, eus, _fuso(pasta)), guardados)
    return [(mensagem["anexo"], ja_guardado or registro) for mensagem, (registro, ja_guardado) in zip(faladas, pares) if mensagem["anexo"]]


def _da_conversa(pasta, caminho, conversa, guardados):
    fuso = _fuso(pasta)
    mensagens, eus = _ler(pasta, caminho, guardados)
    conhecidos = set(linhas(pasta / "terceiros.txt"))
    nomes = _nomes(mensagens, eus)
    if nomes - conhecidos:
        guarda.trocar(pasta / "terceiros.txt", "\n".join(sorted(conhecidos | nomes)) + "\n")
    return whatsapp.registros(conversa, mensagens, eus, fuso)


def _novas(pasta, caminho, conversa, guardados):
    novas = list(whatsapp.sem_repetir(_da_conversa(pasta, caminho, conversa, guardados), guardados))
    yield from novas
    guardados += novas


def partes(pasta):
    lista, guardados = Lista(pasta / "conversas.txt"), _guardados(pasta)
    listadas = [(caminho, lista.conversa_do(caminho.stem)) for caminho in _arquivos(pasta) if lista.pode_ler(caminho.stem)]
    return [_novas(pasta, caminho, conversa, guardados[whatsapp.codigo(conversa)]) for caminho, conversa in listadas]


def _anotar_chegada(pasta, caminho):
    anotadas = pasta / "bruto/whatsapp-apagadas.json"
    chegadas = json.loads(anotadas.read_text(encoding="utf-8")) if anotadas.exists() else {}
    chegadas[caminho.stem] = datetime.fromtimestamp(caminho.stat().st_mtime, UTC).isoformat()
    novo = anotadas.with_suffix(".novo")
    novo.write_text(json.dumps(chegadas, ensure_ascii=False), encoding="utf-8")
    novo.replace(anotadas)


def apagar_guardadas(pasta):
    lista, guardados = Lista(pasta / "conversas.txt"), _guardados(pasta)
    apagadas = 0
    for caminho in _arquivos(pasta) if (pasta / "entrada/whatsapp").exists() else []:
        if not lista.pode_ler(caminho.stem):
            continue
        conversa = lista.conversa_do(caminho.stem)
        desta = guardados[whatsapp.codigo(conversa)]
        try:
            lidos = {(registro["id"], registro["autor"]) for registro in _da_conversa(pasta, caminho, conversa, desta)}
        except whatsapp.ESTRAGADO:
            continue
        if lidos <= {(registro["id"], registro["autor"]) for registro in desta} and whatsapp.so_tem_texto(caminho):
            _anotar_chegada(pasta, caminho)
            caminho.unlink()
            apagadas += 1
    return apagadas
