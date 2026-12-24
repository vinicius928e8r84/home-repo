import re
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256

from scripts.coletor import filtro

TETO_DO_TEXTO = 200_000_000
DATAS_IMPOSSIVEIS = 0.1
MARCA = "\u200e"
INVISIVEIS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
DATA = r"(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d{2}),? (\d{1,2}):(\d{2})(?::(\d{2}))?"
DO_IPHONE = re.compile(rf"^{MARCA}?\[{DATA}\] ([^:]+): ?(.*)$", re.S)
DO_WINDOWS = re.compile(rf"^{MARCA}?{DATA} - (?:([^:]+): )?(.*)$", re.S)
MIDIA_NO_FIM = re.compile(rf"\s*(?:{MARCA}(?P<iphone>[^{MARCA}<>\n]{{3,40}})|<(?P<windows>[^<>\n]{{3,40}})>)\s*$")
AUSENTE = re.compile(r"отсутству|не добавлен|без медиа|omitid|ocult|omitted|nao incluid")
EDITADA = re.compile(rf"\s*{MARCA}?<[^<>\n]*(?:измен|editad|edited)[^<>\n]*>\s*$", re.I)
ESPECIES = (
    ("audio", re.compile(r"аудио|audio")),
    ("imagem", re.compile(r"изображ|imagem|image")),
    ("video", re.compile(r"видео|video")),
    ("figurinha", re.compile(r"стикер|figurinha|sticker")),
)


def _midia(texto):
    achado = MIDIA_NO_FIM.search(texto)
    nome = filtro.dobrar(achado["iphone"] or achado["windows"]) if achado else ""
    if not AUSENTE.search(nome):
        return None, texto
    especie = next((especie for especie, padrao in ESPECIES if padrao.search(nome)), "midia")
    return especie, texto[: achado.start()]


def _separar(texto):
    especie, resto = _midia(EDITADA.sub("", texto))
    if especie is None and texto.startswith(MARCA):
        return "sistema", ""
    limpo = INVISIVEIS.sub("", resto).strip()
    return ("texto" if limpo else especie or "sistema"), limpo


def _quando(achado):
    dia, mes, ano, hora, minuto, segundo = (int(parte or 0) for parte in achado.groups()[:6])
    try:
        return datetime(ano + (2000 if len(achado[3]) == 2 else 0), mes, dia, hora, minuto, segundo)
    except ValueError:
        return None


def _mensagem(achado):
    quando, autor, texto = _quando(achado), *achado.groups()[6:]
    tipo, limpo = _separar(texto) if autor else ("sistema", "")
    return {"quando": quando, "autor": INVISIVEIS.sub("", autor or "").strip(), "tipo": tipo, "texto": limpo}


def ler_exportacao(texto):
    linhas = texto.lstrip("\ufeff").replace("\r\n", "\n").split("\n")
    formato = next((forma for forma in (DO_IPHONE, DO_WINDOWS) if any(map(forma.match, linhas[:20]))), None)
    if formato is None:
        raise RuntimeError("exportação em formato desconhecido")
    comecos = {posicao: _quando(achado) for posicao, linha in enumerate(linhas) if (achado := formato.match(linha))}
    if list(comecos.values()).count(None) > len(comecos) * DATAS_IMPOSSIVEIS:
        raise RuntimeError("exportação com as datas em outra ordem")
    blocos = []
    for posicao, linha in enumerate(linhas):
        if comecos.get(posicao) or not blocos:
            blocos.append(linha)
        else:
            blocos[-1] += "\n" + linha
    achados = (formato.match(bloco.rstrip("\n")) for bloco in blocos)
    return [_mensagem(achado) for achado in achados if achado and _quando(achado)]


def abrir(caminho):
    if caminho.suffix != ".zip":
        return caminho.read_bytes().decode("utf-8", "replace")
    with zipfile.ZipFile(caminho) as pacote:
        textos = [item for item in pacote.infolist() if item.filename.endswith(".txt")]
        if len(textos) != 1 or textos[0].file_size > TETO_DO_TEXTO:
            raise RuntimeError("o pacote não tem um texto só")
        return pacote.read(textos[0]).decode("utf-8", "replace")


def _chave(mensagem, eus):
    papel = "eu" if mensagem["autor"] in eus else "outro"
    return f"{mensagem['quando']:%Y-%m-%d %H:%M}", papel, mensagem["tipo"], filtro.dobrar(mensagem["texto"])


def _curto(*partes):
    return sha256("\0".join(partes).encode()).hexdigest()[:20]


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
            "texto": filtro.sem_dado_de_pessoa(mensagem["texto"]),
            "conversa": _curto(conversa)[:8],
            "autor": "eu" if chave[1] == "eu" else _curto(mensagem["autor"])[:8],
        }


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
