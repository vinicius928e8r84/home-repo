import json
import re
from collections import defaultdict
from datetime import timedelta

from scripts.coletor import filtro, segredo
from scripts.coletor.guarda import momento
from scripts.coletor.temas import temas_intimos

COLADO = "texto colado"
AVISO = "aviso automático"
CODIGO = "código ou comando"
SEGREDO = "segredo ou senha"
CONTATO = "contato ou documento"
LINK = "só link ou anexo"
ENCAMINHADA = "mensagem encaminhada"
INTIMO = "íntimo"
PERTO = "perto de assunto íntimo"
RESERVADO = "dinheiro ou dado de outra pessoa"
NOSSO = "texto nosso"
LISTAS = "sensiveis.json"
PARTES_DAS_LISTAS = ("temas", "sempre", "conversa", "terceiro", "encaminhada", "nao_e_nome", "diagnostico", "reservado")
_listas = {}

LINHAS_DE_COLADO = 15
VIZINHANCA = timedelta(minutes=10)
MARCA_DE_ENCAMINHADA = re.compile(r"(?i)\[(?:encaminhad[ao]|forwarded)")
MARCA_DE_COLADO = re.compile(r"(?m)^\s*(?:>|#{1,6} |\|.*\|\s*$|\*\*[^\n]+\*\*)")
DE_AVISO = re.compile(
    r"\s*(?:\[(?:mesa|time|crew|chief|resumo|lavish|Lembrete|Request interrupted|Your context)\b|</?[a-zA-Z]"
    r"|This session is being continued|The conversation history|Caveat:)"
)
DE_CODIGO = re.compile(
    r"(?m)```|^\s*(?:\$ |(?:git|cd|npm|npx|pip|python3?|sudo|curl|docker|ssh|gh) [-A-Za-z./~])"
    r"|^\s*(?:def|class|function) \w+\s*[(:{]|^\s*(?:from [\w.]+ )?import [\w.]+(?:, \w+)*\s*$|^Traceback "
)
NUMERO_DITO = (
    r"\b(?:zero|um|uma|dois|duas|tr[eê]s|quatro|cinco|seis|meia|sete|oito|nove|dez|onze|doze|treze|quatorze|catorze"
    r"|quinze|dezesseis|dezessete|dezoito|dezenove|vinte|trinta|quarenta|cinquenta|sessenta|setenta|oitenta|noventa"
    r"|cem|cento|duzentos|trezentos|quatrocentos|quinhentos|seiscentos|setecentos|oitocentos|novecentos)\b"
)
ALGARISMOS = r"\d(?:[\s,.-]*\d){3,}"
POR_EXTENSO = rf"{NUMERO_DITO}(?:[\s,.-]+(?:e[\s,.-]+)?{NUMERO_DITO}){{2,}}"
SENHA_FALADA = re.compile(
    r"(?i)\[segredo\]|\b(?:senhas?|password|passwd)\b|\b(?:pwd|pin)\b[^\n]{0,40}?(?:\bé\b|:|=|\bis\b)\s*\S{4,}"
    rf"|\b(?:c[oó]digo|pwd|pin)\b[^\n]{{0,40}}?(?:{ALGARISMOS}|{POR_EXTENSO})"
)
SENHA_SOLTA = re.compile(r"(?=\S*[A-Za-z])(?=\S*\d)\S{6,}")
DOCUMENTO = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
SO_ANEXO = re.compile(r"(?i)(?:https?://\S+|file://\S+|\[(?:imagem|link|image[^\]]*)\]|\s)+")
DE_MAQUINA = re.compile(
    r"\ufeff?(?:\[(?!imagem\]|segredo\]|Image\b)[^\]\n]{1,60}\]|<|The conversation history|Chief do |Leia o arquivo\b|Reply with exactly\b"
    r"|(?:Ordem|Nota|Recado|Complemento|Pedido(?: urgente)?) do )"
)
MARCA_NO_MEIO = re.compile(r"(?m)\[(?:time|mesa|rotina|resumo|crew|chief|lavish|Lembrete)\b[^\]\n]*\]|^\[home-[\w-]+\]")


def digitado(texto):
    texto = texto.strip()
    if DE_MAQUINA.match(texto):
        return ""
    corte = MARCA_NO_MEIO.search(texto)
    return texto[: corte.start()].strip() if corte else texto


class SemListas(Exception):
    pass


def definir(listas):
    _listas.clear()
    if vazias := [parte for parte in PARTES_DAS_LISTAS if not listas.get(parte)]:
        raise SemListas(f"{LISTAS} sem {', '.join(vazias)}")
    _listas.update({parte: [re.compile(padrao) for padrao in listas[parte]] for parte in PARTES_DAS_LISTAS})


def carregar(pasta):
    arquivo = pasta / LISTAS
    definir(json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {})


def _na_lista(parte, texto):
    if not _listas:
        raise SemListas(f"{LISTAS} não foi carregado")
    return any(padrao.search(texto) for padrao in _listas[parte])


def tema_intimo(texto):
    return _na_lista("temas", filtro.dobrar(texto))


def de_terceiro(texto):
    return _na_lista("terceiro", filtro.dobrar(texto))


def nao_e_nome(palavra):
    return _na_lista("nao_e_nome", filtro.dobrar(palavra))


def diagnostico(texto):
    return _na_lista("diagnostico", filtro.dobrar(texto))


def _encaminhada(texto):
    return MARCA_DE_ENCAMINHADA.search(texto) or _na_lista("encaminhada", texto)


def intimo(texto):
    return bool(tema_intimo(texto) or temas_intimos(texto)) or _na_lista("sempre", filtro.dobrar(texto))


def _colado(texto):
    return MARCA_DE_COLADO.search(texto) or sum(bool(linha.strip()) for linha in texto.split("\n")) >= LINHAS_DE_COLADO


def _segredo(texto):
    return segredo.sem_segredo(texto) != texto or SENHA_FALADA.search(texto) or SENHA_SOLTA.fullmatch(texto.strip())


def _contato(texto):
    return filtro.EMAIL.search(texto) or filtro.TELEFONE.search(texto) or DOCUMENTO.search(texto)


REGRAS = (
    (ENCAMINHADA, _encaminhada),
    (AVISO, DE_AVISO.match),
    (COLADO, _colado),
    (CODIGO, DE_CODIGO.search),
    (CONTATO, _contato),
    (SEGREDO, _segredo),
    (LINK, lambda texto: SO_ANEXO.fullmatch(texto.strip())),
    (INTIMO, intimo),
    (RESERVADO, lambda texto: _na_lista("reservado", filtro.dobrar(texto))),
)


def motivo(texto, de_conversa=False):
    achado = next((nome for nome, pega in REGRAS if pega(texto)), "")
    if achado or not de_conversa:
        return achado
    return INTIMO if _na_lista("conversa", filtro.dobrar(texto)) else ""


def chave(registro):
    return registro.get("id") or registro["texto"]


def _sensivel(texto):
    return motivo(texto, de_conversa=True) in (INTIMO, SEGREDO, CONTATO, RESERVADO)


def perto_do_intimo(registros):
    conversas = defaultdict(list)
    for registro in registros:
        conversas[registro.get("conversa")].append((momento(registro["data"]), registro))
    vizinhos = set()
    for mensagens in conversas.values():
        focos = [quando for quando, registro in mensagens if _sensivel(registro["texto"])]
        vizinhos |= {chave(registro) for quando, registro in mensagens if any(abs(quando - hora) <= VIZINHANCA for hora in focos)}
    return vizinhos
