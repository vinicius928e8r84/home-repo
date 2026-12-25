import itertools
import json
import re
from datetime import datetime, timedelta
from typing import NamedTuple

from scripts.coletor import guarda, whatsapp
from scripts.coletor.saude_comum import (
    FORTALEZA,
    LIMITE_SEM_RODAR,
    Sinais,
    conferir_perda,
    entraram,
    ler_texto,
    mudou_em,
    quando,
    total_anterior,
)
from scripts.coletor.whatsapp_lista import Lista, linhas

NAO_ABERTA_DEMAIS = timedelta(hours=72)
SILENCIO_MINIMO = 3
JANELA_DO_NORMAL = timedelta(days=90)
REDONDO = 1000
NAO_LEU = "O coletor não conseguiu ler o que foi exportado."


def _nomes(web):
    try:
        nomes = json.loads(ler_texto(web / "nomes.json"))
    except ValueError:
        return {}
    return nomes if isinstance(nomes, dict) else {}


def _quando_entram(web, agora):
    try:
        bons = int(ler_texto(web / "bons").split()[0])
    except (ValueError, IndexError):
        bons = 0
    hoje = agora.astimezone(FORTALEZA).date()
    return {
        conversa: hoje + timedelta(days=3 - bons + 2 * onda)
        for onda, linha in enumerate(linhas(web / "fila.txt"))
        for conversa in linha.split()
    }


def _resultado(texto, arquivo):
    achados = re.findall(rf"^[\d:]+ {re.escape(arquivo)} (.+)$", texto, re.MULTILINE)
    return achados[-1].removeprefix("RESULTADO ").strip() if achados else None


class Rodada(NamedTuple):
    lugares: object
    servico: object
    agora: object
    antes: dict


class Diaria(NamedTuple):
    arquivo: str
    nomeada: str
    datas: list


def _chegou(persona, arquivo):
    no_disco = mudou_em(persona / f"entrada/whatsapp/{arquivo}.zip")
    if no_disco:
        return no_disco
    anotadas = ler_texto(persona / "bruto/whatsapp-apagadas.json")
    try:
        return datetime.fromisoformat(json.loads(anotadas)[arquivo])
    except (ValueError, KeyError, TypeError):
        return None


def _sem_exportacao(sinais, rodada, arquivo, rodou):
    entrou = mudou_em(rodada.lugares.web / "diario.txt")
    onda = re.findall(
        r"^entram na proxima: (.+)$",
        ler_texto(rodada.lugares.web / "diario-ultimo.txt"),
        re.MULTILINE,
    )
    ja_era = total_anterior(f"diaria:{arquivo}", rodada.antes, rodada.agora)
    recente = entrou and entrou > rodou and ja_era is None
    if recente or arquivo in " ".join(onda).split():
        sinais.amarelo(
            "Entrou agora na lista diária: a primeira rodada é a próxima.",
            problema=False,
        )
    else:
        sinais.vermelho("Esta conversa ficou de fora da última rodada.")


def _arquivo_que_chegou(sinais, exportado, chegou, agora):
    if chegou is None or agora - chegou > LIMITE_SEM_RODAR:
        sinais.vermelho("A rodada disse que deu certo, mas o arquivo novo não chegou.")
        return
    if not exportado.exists():
        return
    try:
        total = len(whatsapp.ler_arquivo(exportado))
    except whatsapp.ESTRAGADO:
        sinais.vermelho("O arquivo exportado veio estragado.")
        return
    if total and total % REDONDO == 0:
        sinais.amarelo(
            f"O arquivo veio com um número redondo de mensagens ({total}): pode ter cortado."
        )


def _temporarias(sinais, datas):
    desde = (
        f" Sem coleta desde {max(datas).astimezone(FORTALEZA):%d/%m}." if datas else ""
    )
    sinais.vermelho(
        "Mensagens temporárias (90 dias): o WhatsApp Web não exporta." + desde
    )


def _exportacao(sinais, rodada, conversa):
    ultimo, agora = rodada.lugares.web / "diario-ultimo.txt", rodada.agora
    arquivo, rodou = conversa.arquivo, mudou_em(ultimo)
    exportado = rodada.lugares.persona / f"entrada/whatsapp/{arquivo}.zip"
    chegou = _chegou(rodada.lugares.persona, arquivo)
    resultado = _resultado(ler_texto(ultimo), arquivo)
    if resultado is None:
        _sem_exportacao(sinais, rodada, arquivo, rodou)
    elif resultado.startswith("NaoLida"):
        marcar = (
            sinais.vermelho
            if chegou is None or agora - chegou > NAO_ABERTA_DEMAIS
            else sinais.amarelo
        )
        marcar(
            "Há mensagem sem abrir no seu WhatsApp: a exportação ficou para a próxima."
        )
    elif resultado.startswith("Temporarias"):
        _temporarias(sinais, conversa.datas)
    elif not resultado.startswith("ok"):
        sinais.vermelho("A exportação não deu certo na última rodada.")
    else:
        _arquivo_que_chegou(sinais, exportado, chegou, agora)


def _silencio(sinais, datas, agora):
    if not datas:
        return sinais.amarelo("Não há nenhuma mensagem guardada desta conversa.")
    ultima = max(datas)
    dias = sorted(
        {
            data.astimezone(FORTALEZA).date()
            for data in datas
            if data > ultima - JANELA_DO_NORMAL
        }
    )
    maior = max(
        ((depois - antes).days for antes, depois in itertools.pairwise(dias)), default=0
    )
    parada = (agora.astimezone(FORTALEZA).date() - dias[-1]).days
    if parada > max(SILENCIO_MINIMO, 2 * maior):
        sinais.amarelo(f"Conversa parada há {parada} dias, mais que o normal dela.")
    return None


def _diaria(sinais, rodada, conversa):
    ultimo = rodada.lugares.web / "diario-ultimo.txt"
    resultado = _resultado(ler_texto(ultimo), conversa.arquivo)
    if not rodada.servico.consultado:
        sinais.vermelho("Não consegui consultar o serviço do WhatsApp.")
    elif rodada.servico.proxima is None:
        sinais.vermelho("A exportação do WhatsApp está desligada.")
    rodou = mudou_em(ultimo)
    parada = rodou is None or rodada.agora - rodou > LIMITE_SEM_RODAR
    if not conversa.nomeada:
        sinais.vermelho("Sem exportar: falta o nome desta conversa no WhatsApp.")
    elif parada:
        sinais.vermelho("O WhatsApp não é exportado há mais de um dia.")
    elif not rodada.servico.rodando:
        _exportacao(sinais, rodada, conversa)
    if resultado is None:
        return "ainda não rodou"
    return quando(mudou_em(ultimo), rodada.agora)


def _em_dia(rodada, arquivo):
    chegou = _chegou(rodada.lugares.persona, arquivo)
    return chegou is not None and rodada.agora - chegou <= LIMITE_SEM_RODAR


def _guardadas(persona):
    datas = {}
    for registro in guarda.ler(persona / "bruto/whatsapp.jsonl"):
        datas.setdefault(registro.get("conversa"), []).append(
            guarda.momento(registro["data"])
        )
    return datas


def _geral(persona, lista, leitura_falhou, diarias):
    sinais = Sinais()
    if not (persona / "conversas.txt").exists():
        sinais.vermelho(
            "A lista conversas.txt não existe: o coletor não lê nenhuma conversa."
        )
    elif not lista.legivel:
        sinais.vermelho(
            "A lista conversas.txt não está em UTF-8: o coletor não lê nenhuma conversa."
        )
    elif leitura_falhou and not diarias:
        sinais.vermelho(NAO_LEU)
    if not sinais.problema:
        return []
    return [
        sinais.item(
            chave="whatsapp",
            nome="WhatsApp",
            total=0,
            ultima_rodada="sem registro",
            dado_mais_novo="sem registro",
            entraram="sem registro",
            proxima_rodada="sem registro",
        )
    ]


def montar(rodada, leitura_falhou):
    lugares, servico, agora, antes = rodada
    lista, datas = Lista(lugares.persona / "conversas.txt"), _guardadas(lugares.persona)
    nomes = _nomes(lugares.web)
    diarias, fila = (
        set(linhas(lugares.web / "diario.txt")),
        _quando_entram(lugares.web, agora),
    )
    itens = _geral(lugares.persona, lista, leitura_falhou, diarias)
    fora = {nome: None for nome in diarias if lista.conversa_do(nome) is None}
    for arquivo, conversa in sorted({**lista.arquivos, **fora}.items()):
        desta = datas.get(whatsapp.codigo(conversa), []) if conversa else []
        sinais, diaria = Sinais(), arquivo in diarias
        if arquivo in fora:
            sinais.vermelho("Esta conversa falta em conversas.txt: o coletor não a lê.")
        elif not lista.pode_ler(arquivo):
            sinais.vermelho(
                "Esta conversa está numa linha errada de conversas.txt: o coletor não a lê."
            )
        else:
            chave = f"whatsapp:{arquivo}"
            conferir_perda(sinais, (chave, len(desta)), antes, agora)
        ultima_rodada = "não roda"
        if diaria:
            esta = Diaria(arquivo, nomes.get(arquivo), desta)
            ultima_rodada = _diaria(sinais, rodada, esta)
            if leitura_falhou:
                sinais.vermelho(NAO_LEU)
            if _em_dia(rodada, arquivo):
                _silencio(sinais, desta, agora)
        elif arquivo in fila:
            sinais.amarelo(
                f"Ainda não atualiza sozinha; entra em {fila[arquivo]:%d/%m}.",
                problema=False,
            )
        else:
            sinais.amarelo("Não atualiza sozinha.", problema=False)
        chave = f"whatsapp:{arquivo}"
        itens.append(
            sinais.item(
                chave=chave,
                nome=nomes.get(arquivo) or arquivo.removesuffix("-chat"),
                total=len(desta),
                ultima_rodada=ultima_rodada,
                dado_mais_novo=quando(max(desta, default=None), agora),
                entraram=entraram((chave, len(desta)), antes, agora),
                proxima_rodada=quando(servico.proxima, agora) if diaria else "não roda",
                conferindo=diaria and servico.rodando,
            )
        )
    return itens
