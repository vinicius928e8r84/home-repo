import re
import zipfile
import zlib
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import pairwise
from math import inf

from scripts.coletor import filtro, pessoa
from scripts.coletor.guarda import momento

TETO_DO_TEXTO = 200_000_000
DATAS_IMPOSSIVEIS = 0.1
COM_SENHA = 1
MARCA = "\u200e"
INVISIVEIS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
DATA = r"(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d{2}),? (\d{1,2}):(\d{2})(?::(\d{2}))?(?:[ \u202f]([AP]M))?"
PRIMEIRO_DIA = re.compile(r"^## \D*(\d{1,2})\b", re.M)
COMECO_DO_MD = 4000
RESUMO = "chat.md"
MESMA_HORA = timedelta(seconds=1)
PARECIDAS = 0.6
MENCAO = re.compile(r"@\S+")
ESTRAGADO = (RuntimeError, OSError, ValueError, EOFError, zipfile.BadZipFile, zlib.error)
DO_IPHONE = re.compile(rf"^{MARCA}?\[{DATA}\] (?:- |([^:]+): ?)(.*)$", re.S)
DO_WINDOWS = re.compile(rf"^{MARCA}?{DATA} - (?:([^:]+): )?(.*)$", re.S)
MIDIA_NO_FIM = re.compile(rf"\s*(?:{MARCA}(?P<iphone>[^{MARCA}<>\n]{{3,40}})|<(?P<windows>[^<>\n]{{3,40}})>)\s*$")
MIDIA_NO_COMECO = re.compile(r"^<([^<>\n]{3,40})>")
AUSENTE = re.compile(r"отсутству|не добавлен|без медиа|omitid|ocult|omitted|nao incluid|\(album\)")
EDITADA = re.compile(rf"\s*{MARCA}?<[^<>\n]*(?:измен|editad|edited)[^<>\n]*>\s*$", re.I)
ESPECIES = (
    ("audio", re.compile(r"аудио|голосов|audio|mensagem de voz|voice message|\.(?:opus|ogg|m4a|mp3|aac|amr|wav)$")),
    ("figurinha", re.compile(r"стикер|figurinha|sticker|\.webp$")),
    ("video", re.compile(r"видео|video|\.(?:mp4|mov|3gp|gif)$")),
    ("imagem", re.compile(r"изображ|imagem|image|photo|\.(?:jpe?g|png|heic|heif)$")),
)
NOME_DE_ANEXO = r"(?P<nome>[^<>\n]{1,200}\.\w{2,5})"
ANEXOS = (
    re.compile(rf"\s*{MARCA}?<(?P<rotulo>[^<>:\n]{{2,20}}): {NOME_DE_ANEXO}>"),
    re.compile(rf"^{MARCA}?{NOME_DE_ANEXO} \((?P<rotulo>[^()\n]{{3,30}})\)", re.M),
)
ANEXADO = re.compile(r"(?:^|\s)(?:anexad|attached|adjunt|прикрепл|добавлен|вложен)")


def _especie(nome):
    return next((especie for especie, padrao in ESPECIES if padrao.search(nome)), "midia")


def _anexo(texto):
    for padrao in ANEXOS:
        achado = padrao.search(texto)
        if achado and (MARCA in achado[0] or ANEXADO.search(filtro.dobrar(achado["rotulo"]))):
            resto = texto[: achado.start()] + texto[achado.end() :]
            return _especie(filtro.dobrar(achado["nome"])), resto, achado["nome"]
    return None


def _midia(texto):
    if anexo := _anexo(texto):
        return anexo[:2]
    comeco = MIDIA_NO_COMECO.match(texto)
    if comeco and AUSENTE.search(nome := filtro.dobrar(comeco[1])):
        return _especie(nome), texto[comeco.end() :]
    achado = MIDIA_NO_FIM.search(texto)
    nome = filtro.dobrar(achado["iphone"] or achado["windows"]) if achado else ""
    if not AUSENTE.search(nome):
        return None, texto
    return _especie(nome), texto[: achado.start()]


def _separar(texto):
    especie, resto = _midia(EDITADA.sub("", texto))
    if especie is None and texto.startswith(MARCA):
        return "sistema", ""
    limpo = INVISIVEIS.sub("", resto).strip()
    return ("texto" if limpo else especie or "sistema"), limpo


def _data(partes, mes_primeiro=False):
    dia, mes, ano, hora, minuto, segundo = (int(parte or 0) for parte in partes[:6])
    if mes_primeiro:
        dia, mes = mes, dia
    if metade := partes[6]:
        if not 1 <= hora <= 12:
            return None
        hora = hora % 12 + (12 if metade == "PM" else 0)
    try:
        return datetime(ano + (2000 if len(partes[2]) == 2 else 0), mes, dia, hora, minuto, segundo)
    except ValueError:
        return None


def _mensagem(achado, quando):
    autor, texto = achado.groups()[7:]
    tipo, limpo = _separar(texto) if autor else ("sistema", "")
    anexo = _anexo(texto) if tipo == "audio" else None
    return {
        "quando": quando,
        "autor": INVISIVEIS.sub("", autor or "").strip(),
        "tipo": tipo,
        "texto": limpo,
        "anexo": INVISIVEIS.sub("", anexo[2]).strip() if anexo else "",
    }


def _erros(datas):
    possiveis = [data for data in datas if data]
    impossiveis = len(datas) - len(possiveis)
    if impossiveis > len(datas) * DATAS_IMPOSSIVEIS:
        return inf
    return impossiveis + sum(seguinte < anterior for anterior, seguinte in pairwise(possiveis))


def _comecos(linhas, formato):
    achados = {posicao: achado for posicao, linha in enumerate(linhas) if (achado := formato.match(linha))}
    inteiras = {posicao for posicao in achados if posicao == 0 or linhas[posicao - 1].endswith("\r")}
    fecha_com_cr = linhas[0].endswith("\r") or len(inteiras) * 2 > len(achados)
    return {posicao: achados[posicao] for posicao in inteiras} if fecha_com_cr else achados


def _datas(comecos, primeiro_dia):
    partes = [achado.groups()[:7] for achado in comecos]
    dia_antes, mes_antes = ([_data(parte, mes_primeiro) for parte in partes] for mes_primeiro in (False, True))
    if dia_antes == mes_antes:
        return dia_antes
    ordens = [dia_antes, mes_antes] if partes[0][6] else [dia_antes]
    melhor = min(_erros(dia_antes), _erros(mes_antes))
    servem = [
        datas
        for datas in ordens
        if _erros(datas) == melhor < inf and (primeiro_dia is None or (datas[0] and datas[0].day == primeiro_dia))
    ]
    if not servem:
        raise RuntimeError("exportação com as datas em outra ordem")
    if len(servem) > 1:
        raise RuntimeError("não dá para saber se a data é dia/mês ou mês/dia: exporte um período maior")
    return servem[0]


def ler_exportacao(texto, primeiro_dia=None):
    linhas = texto.lstrip("\ufeff").split("\n")
    formato = next((forma for forma in (DO_IPHONE, DO_WINDOWS) if any(map(forma.match, linhas[:20]))), None)
    if formato is None:
        raise RuntimeError("exportação em formato desconhecido")
    comecos = _comecos(linhas, formato)
    datas = dict(zip(comecos, _datas(comecos.values(), primeiro_dia)))
    blocos = []
    for posicao, linha in enumerate(linhas):
        if datas.get(posicao):
            blocos.append((linha, datas[posicao]))
        elif blocos:
            blocos[-1] = (blocos[-1][0] + "\n" + linha, blocos[-1][1])
    return [_mensagem(formato.match(bloco.replace("\r\n", "\n").rstrip("\r\n")), quando) for bloco, quando in blocos]


def abrir(caminho):
    if caminho.suffix != ".zip":
        return caminho.read_bytes().decode("utf-8", "replace")
    with zipfile.ZipFile(caminho) as pacote:
        if any(item.flag_bits & COM_SENHA for item in pacote.infolist()):
            raise RuntimeError("o pacote tem senha")
        textos = [item for item in pacote.infolist() if item.filename.endswith(".txt")]
        if len(textos) != 1 or textos[0].file_size > TETO_DO_TEXTO:
            raise RuntimeError("o pacote não tem um texto só")
        return pacote.read(textos[0]).decode("utf-8", "replace")


def _primeiro_dia(caminho):
    if caminho.suffix != ".zip":
        return None
    with zipfile.ZipFile(caminho) as pacote:
        if RESUMO not in pacote.namelist():
            return None
        with pacote.open(RESUMO) as resumo:
            achado = PRIMEIRO_DIA.search(resumo.read(COMECO_DO_MD).decode("utf-8", "replace"))
    return int(achado[1]) if achado else None


def ler_arquivo(caminho):
    return ler_exportacao(abrir(caminho), _primeiro_dia(caminho))


def _nomes_no_pacote(caminho):
    if caminho.suffix != ".zip":
        return {caminho.name}
    with zipfile.ZipFile(caminho) as pacote:
        return set(pacote.namelist())


def do_computador(caminho):
    try:
        return RESUMO in _nomes_no_pacote(caminho)
    except ESTRAGADO:
        return False


def so_tem_texto(caminho):
    return len(_nomes_no_pacote(caminho) - {RESUMO}) == 1


def _chave(mensagem, eus):
    papel = "eu" if mensagem["autor"] in eus else "outro"
    return f"{mensagem['quando']:%Y-%m-%d %H:%M}", papel, mensagem["tipo"], filtro.dobrar(mensagem["texto"])


def _curto(*partes):
    return sha256("\0".join(partes).encode()).hexdigest()[:20]


def codigo(conversa):
    return _curto(conversa)[:8]


def registros(conversa, mensagens, eus, fuso):
    vezes = Counter()
    for mensagem in mensagens:
        if mensagem["tipo"] == "sistema":
            continue
        chave = _chave(mensagem, eus)
        vezes[chave] += 1
        yield {
            "id": f"whatsapp:{_curto(conversa, *chave, str(vezes[chave]))}",
            "fonte": "whatsapp",
            "data": mensagem["quando"].replace(tzinfo=fuso).isoformat(),
            "tipo": mensagem["tipo"],
            "texto": pessoa.sem_dado_de_pessoa(mensagem["texto"]),
            "conversa": codigo(conversa),
            "autor": "eu" if chave[1] == "eu" else _curto(mensagem["autor"])[:8],
        }


def _texto(registro):
    return MENCAO.sub("@", filtro.dobrar(registro["texto"]))


def _mesma(registro, guardado, autores):
    if registro["tipo"] != guardado["tipo"]:
        return False
    if registro["autor"] == guardado["autor"]:
        return SequenceMatcher(None, _texto(registro), _texto(guardado), autojunk=False).ratio() >= PARECIDAS
    pode_ser_a_mesma_pessoa = "eu" != registro["autor"] and guardado["autor"] not in autores | {"eu"}
    return pode_ser_a_mesma_pessoa and _texto(registro) == _texto(guardado)


def _perto(registro, faltam):
    quando = momento(registro["data"])
    return [guardado for passo in (0, -1, 1) for guardado in faltam[quando + passo * MESMA_HORA]]


def casar(novos, guardados):
    novos = list(novos)
    conhecidos, ids = ({registro["id"] for registro in lado} for lado in (guardados, novos))
    autores = {registro["autor"] for registro in novos}
    faltam = defaultdict(list)
    for guardado in guardados:
        if guardado["id"] not in ids:
            faltam[momento(guardado["data"])].append(guardado)
    for registro in novos:
        if registro["id"] in conhecidos:
            yield registro, registro
            continue
        igual = next((guardado for guardado in _perto(registro, faltam) if _mesma(registro, guardado, autores)), None)
        if igual:
            faltam[momento(igual["data"])].remove(igual)
        yield registro, igual


def sem_repetir(novos, guardados):
    return (registro for registro, ja_guardado in casar(novos, guardados) if not ja_guardado)


def _contar(mensagens, eus):
    return Counter(_chave(mensagem, eus) for mensagem in mensagens if mensagem["tipo"] != "sistema")


def comparar(nova, base, eus):
    if not nova or not base:
        return {"periodo": None}
    inicio = max(nova[0]["quando"], base[0]["quando"]).replace(second=0) + timedelta(minutes=1)
    fim = min(nova[-1]["quando"], base[-1]["quando"]).replace(second=0)
    contas = [
        _contar([mensagem for mensagem in lado if inicio <= mensagem["quando"] < fim], eus) for lado in (base, nova)
    ]
    faltam = contas[0] - contas[1]
    resumo = {
        "periodo": (inicio, fim),
        "antes_da_nova": sum(mensagem["quando"] < inicio for mensagem in base),
        "sobram": (contas[1] - contas[0]).total(),
    }
    for nome, papel, audio in (("minhas", "eu", False), ("meus_audios", "eu", True), ("dos_outros", "outro", False)):
        deste = [chave for chave in contas[0] if chave[1] == papel and (not audio or chave[2] == "audio")]
        resumo[nome] = (sum(faltam[chave] for chave in deste), sum(contas[0][chave] for chave in deste))
    return resumo
