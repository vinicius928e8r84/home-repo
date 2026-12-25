import json
import re
from collections import Counter
from datetime import timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from scripts.coletor import github, guarda, saude_conversas
from scripts.coletor.saude_comum import (
    LIMITE_SEM_RODAR,
    Sinais,
    conferir_perda,
    entraram,
    ler_texto,
    mudou_em,
    quando,
)
from scripts.coletor.whatsapp_lista import Lista

FORTALEZA = ZoneInfo("America/Fortaleza")
NOMES = {
    "ia": "Conversas com IA",
    "github": "GitHub",
    "lavish": "Páginas que você comentou",
    "x": "X",
}
DIAS_SEM_NOVIDADE = {"ia": (2, 4), "github": (2, 4), "lavish": (4, 7), "x": (3, 5)}
NOVOS = r"^{}: (\d+) novos"
PROBLEMA = r"^{}: (falhou|ainda sem)"
FALHOU = r"^\w+: falhou"


class Lugares(NamedTuple):
    persona: object
    rotina: object
    web: object


class Servico(NamedTuple):
    proxima: object
    resultado: str
    rodando: bool
    consultado: bool = True


class Leitura(NamedTuple):
    texto: str
    servico: Servico
    rodou: object
    agora: object
    lista_certa: bool


def _achar(padrao, fonte, texto):
    return re.search(padrao.format(fonte), texto, re.MULTILINE)


def _linha_da_fonte(sinais, fonte, texto):
    problema = _achar(PROBLEMA, fonte, texto)
    if problema and problema[1] == "falhou":
        sinais.vermelho("A última rodada falhou nesta fonte.")
    elif problema:
        sinais.vermelho(
            "Está sem login: não está lendo."
            if fonte == "x"
            else "Falta o que esta fonte precisa para ser lida."
        )
    elif not _achar(NOVOS, fonte, texto):
        sinais.vermelho("Esta fonte não rodou na última vez.")


def _terminou_bem(leitura):
    saida = re.search(r"^saida (\d+)$", leitura.texto, re.MULTILINE)
    codigo, resultado = saida and saida[1], leitura.servico.resultado
    if codigo == "1" and resultado in ("success", "exit-code"):
        return not leitura.lista_certa or bool(
            re.search(FALHOU, leitura.texto, re.MULTILINE)
        )
    return codigo == "0" and resultado == "success"


def _whatsapp_nao_foi_lido(leitura):
    if _achar(PROBLEMA, "whatsapp", leitura.texto):
        return True
    return not leitura.servico.rodando and not _achar(NOVOS, "whatsapp", leitura.texto)


def _rodada(sinais, fonte, leitura):
    if not leitura.servico.consultado:
        sinais.vermelho("Não consegui consultar o serviço da coleta.")
    elif leitura.servico.proxima is None:
        sinais.vermelho("A coleta está desligada: não vai rodar sozinha.")
    if leitura.rodou is None:
        sinais.vermelho("Não há registro de nenhuma rodada.")
        return
    if leitura.agora - leitura.rodou > LIMITE_SEM_RODAR:
        sinais.vermelho("A coleta não roda há mais de um dia.")
    if leitura.servico.rodando:
        return
    _linha_da_fonte(sinais, fonte, leitura.texto)
    if leitura.servico.consultado and not _terminou_bem(leitura):
        sinais.vermelho("A última rodada não terminou bem.")


def _novidade(sinais, fonte, mais_novo, agora):
    if mais_novo is None:
        return sinais.vermelho("Não há nada guardado desta fonte.")
    dias = (
        agora.astimezone(FORTALEZA).date() - mais_novo.astimezone(FORTALEZA).date()
    ).days
    amarelo, vermelho = DIAS_SEM_NOVIDADE[fonte]
    frase = f"Está há {dias} dias sem nada novo, mais que o normal."
    if dias >= vermelho:
        sinais.vermelho(frase)
    elif dias >= amarelo:
        sinais.amarelo(frase)
    return None


def _leitura_do_x(sinais, persona, agora):
    try:
        estado = json.loads(ler_texto(persona / "bruto/x-estado.json"))
        lido = guarda.momento(estado["ate"])
    except (ValueError, KeyError, TypeError):
        return sinais.vermelho("O X está sem leitura: não há registro da última.")
    if agora - lido > LIMITE_SEM_RODAR:
        sinais.vermelho(f"O X está sem leitura desde {quando(lido, agora)}.")
    if estado.get("parado"):
        sinais.vermelho("A leitura do X parou no limite de leituras.")
    if any(estado.get("falta", {}).values()):
        sinais.amarelo("A leitura do X ficou pela metade.")
    return None


def _redondos(sinais, fonte, registros, texto):
    novos = _achar(NOVOS, fonte, texto)
    contas = [int(novos[1])] if novos else []
    if fonte == "github":
        por_tipo = Counter(registro.get("tipo") for registro in registros)
        contas += [
            total for total in por_tipo.values() if total == github.TETO_DA_BUSCA
        ]
    for total in contas:
        if total and total % github.TETO_DA_BUSCA == 0:
            sinais.amarelo(
                f"Veio um número redondo ({total}): pode ter cortado no limite."
            )


def _fonte(fonte, persona, leitura, antes):
    registros = guarda.ler(persona / "bruto" / f"{fonte}.jsonl")
    mais_novo = max(
        (guarda.momento(registro["data"]) for registro in registros), default=None
    )
    sinais, agora = Sinais(), leitura.agora
    _rodada(sinais, fonte, leitura)
    conferir_perda(sinais, (fonte, len(registros)), antes, agora)
    _novidade(sinais, fonte, mais_novo, agora)
    if fonte == "x":
        _leitura_do_x(sinais, persona, agora)
    _redondos(sinais, fonte, registros, leitura.texto)
    novos = _achar(NOVOS, fonte, leitura.texto)
    return sinais.item(
        chave=fonte,
        nome=NOMES[fonte],
        total=len(registros),
        ultima_rodada=quando(leitura.rodou, agora),
        dado_mais_novo=quando(mais_novo, agora),
        entraram=entraram(
            (fonte, len(registros)), antes, agora, novos and int(novos[1])
        ),
        proxima_rodada=quando(leitura.servico.proxima, agora),
        conferindo=leitura.servico.rodando,
    )


def montar(lugares, servicos, agora, antes=None):
    antes = antes or {}
    ultimo = lugares.rotina / "ultimo.txt"
    lista_certa = Lista(lugares.persona / "conversas.txt").certa()
    leitura = Leitura(
        ler_texto(ultimo), servicos["coletor"], mudou_em(ultimo), agora, lista_certa
    )
    fontes = [_fonte(fonte, lugares.persona, leitura, antes) for fonte in NOMES]
    zap = saude_conversas.Rodada(lugares, servicos["whatsapp"], agora, antes)
    conversas = saude_conversas.montar(zap, _whatsapp_nao_foi_lido(leitura))
    return {
        "atualizado": agora.astimezone(FORTALEZA).isoformat(timespec="seconds"),
        "fontes": fontes,
        "conversas": conversas,
    }


def passo_de_dias(antes, estado, agora, manter=8):
    hoje = str(agora.astimezone(FORTALEZA).date())
    totais = {
        item["chave"]: item["total"] for item in estado["fontes"] + estado["conversas"]
    }
    diarias = {
        item["chave"].replace("whatsapp:", "diaria:"): 1
        for item in estado["conversas"]
        if item["chave"].startswith("whatsapp:")
        and item["proxima_rodada"] != "não roda"
    }
    dias = {**antes, hoje: totais | diarias}
    limite = str((agora - timedelta(days=manter)).astimezone(FORTALEZA).date())
    return {dia: valor for dia, valor in dias.items() if dia >= limite}
