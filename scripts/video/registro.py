import json
import os
import re
import unicodedata
from datetime import datetime

from scripts.video import rodadas

FERRAMENTA = "video 0.1.0"
ARQUIVO = "registro.jsonl"
COMUNS = ("quando", "serie", "parte", "etapa", "tipo", "quem", "ferramenta")
TIPOS_DA_ETAPA = {
    "ideia": set(),
    "roteiro": {"rodada"},
    "motion": set(),
    "conferir": set(),
    "ensaio": {"tentativa"},
    "gravacao": {"ambiente", "tomada", "carimbo"},
    "takes": {"candidata", "escolha"},
    "edicao": {"decisao", "versao"},
    "revisao": {"comentario"},
    "publicacao": {"envio", "numeros"},
    "retro": {"mudanca", "regra"},
}
TIPOS_DE_QUALQUER_ETAPA = {"sessao", "pedido", "presenca"}
OBRIGATORIOS = {
    "tentativa": ("unidade", "medidas"),
    "tomada": ("arquivo", "inicio_s", "fim_s", "tomada", "intencao"),
    "carimbo": ("cobertura",),
    "candidata": ("arquivo", "medidas"),
    "escolha": ("motivo",),
    "versao": ("arquivo",),
    "comentario": ("nivel", "texto"),
    "envio": ("link", "degrau"),
    "regra": ("destino",),
    "rodada": ("rodada", "saiu", "respondeu", "comentarios", "audio", "contexto"),
    "sessao": ("worker", "modelo", "horas", "tokens"),
    "pedido": ("modelo", "caminho", "custo_usd"),
    "presenca": ("horas", "fonte"),
}
VALORES = {
    "intencao": {"segura", "conversacional", "expressiva"},
    "unidade": {"palavra", "tres palavras", "bloco", "frase", "palavras fortes", "paragrafo"},
    "jeito": {"neutra", "enfatica", "emotiva"},
    "nivel": {"automatica", "ia", "dono"},
    "destino": {"trava", "estilo", "exercicio"},
    "caminho": {"assinatura", "api"},
}
NUMEROS = ("inicio_s", "fim_s", "duracao_s", "horas", "tokens", "entrada", "saida", "cache_lido", "cache_escrito", "custo_usd", "custo_brl", "cota_7d_pct")
CORES = ("verde", "amarela", "vermelha")
PASTA_DA_PARTE = re.compile(r"^parte-(\d+)$")


def simplificar(texto):
    sem_acento = unicodedata.normalize("NFD", str(texto)).encode("ascii", "ignore").decode()
    return sem_acento.strip().lower()


def e_numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def e_inteiro(valor):
    return isinstance(valor, int) and not isinstance(valor, bool)


def erros_de_quando(valor):
    if not isinstance(valor, str):
        return ["quando: precisa ser um texto com data, hora e fuso"]
    try:
        instante = datetime.fromisoformat(valor)
    except ValueError:
        return [f"quando: {valor!r} não é uma data ISO 8601"]
    if instante.tzinfo is None:
        return [f"quando: {valor!r} está sem fuso (use -03:00 ou o fuso da máquina)"]
    return []


def erros_de_tipos(linha):
    erros = []
    for campo in ("serie", "quem", "ferramenta"):
        if not isinstance(linha.get(campo), str) or not linha[campo].strip():
            erros.append(f"{campo}: texto obrigatório")
    parte = linha.get("parte")
    if not e_inteiro(parte) or parte < 1:
        erros.append("parte: número inteiro a partir de 1")
    return erros


def erros_de_etapa_e_tipo(linha):
    etapa, tipo = linha.get("etapa"), linha.get("tipo")
    if etapa not in TIPOS_DA_ETAPA:
        return [f"etapa: {etapa!r} não existe; as etapas são {', '.join(TIPOS_DA_ETAPA)}"]
    aceitos = TIPOS_DA_ETAPA[etapa] | TIPOS_DE_QUALQUER_ETAPA
    if tipo not in aceitos:
        return [f"tipo: {tipo!r} não existe na etapa {etapa}; os tipos são {', '.join(sorted(aceitos))}"]
    return []


def erros_dos_obrigatorios(linha):
    faltam = [c for c in OBRIGATORIOS.get(linha.get("tipo"), ()) if linha.get(c) in (None, "")]
    return [f"{c}: obrigatório na linha do tipo {linha['tipo']}" for c in faltam]


def erros_dos_valores(linha):
    erros = []
    for campo, aceitos in VALORES.items():
        if campo in linha and simplificar(linha[campo]) not in aceitos:
            erros.append(f"{campo}: {linha[campo]!r} não é um de {', '.join(sorted(aceitos))}")
    for campo in NUMEROS:
        if campo in linha and not e_numero(linha[campo]):
            erros.append(f"{campo}: precisa ser número")
    return erros


def erros_do_trecho(linha):
    erros = []
    if "tomada" in linha and not (e_inteiro(linha["tomada"]) and 1 <= linha["tomada"] <= 3):
        erros.append("tomada: número inteiro de 1 a 3 (a regra é no máximo 3 tomadas por cena)")
    inicio, fim = linha.get("inicio_s"), linha.get("fim_s")
    if e_numero(inicio) and e_numero(fim) and fim <= inicio:
        erros.append("fim_s: precisa ser maior que inicio_s")
    return erros


def erros_das_medidas(linha):
    medidas = linha.get("medidas")
    if medidas is None:
        return []
    if not isinstance(medidas, dict):
        return ["medidas: precisa ser um objeto"]
    motivos = medidas.get("erro") or {}
    sem_motivo = [c for c, v in medidas.items() if v is None and c != "erro" and c not in motivos]
    return [f"medidas.{c}: null precisa do motivo em medidas.erro.{c}" for c in sem_motivo]


def erros_da_prosodia(linha):
    prosodia = linha.get("prosodia")
    if prosodia is None:
        return []
    if not isinstance(prosodia, dict) or set(prosodia) - set(CORES):
        return [f"prosodia: objeto só com as cores {', '.join(CORES)}"]
    if not all(e_inteiro(v) and v >= 0 for v in prosodia.values()):
        return ["prosodia: a contagem de cada cor é um inteiro, zero ou mais"]
    return []


def validar(linha):
    if not isinstance(linha, dict):
        return ["a linha precisa ser um objeto JSON"]
    faltam = [c for c in COMUNS if c not in linha]
    if faltam:
        return [f"campo obrigatório de toda linha: {c}" for c in faltam]
    validadores = (
        erros_de_tipos, erros_de_etapa_e_tipo, erros_dos_obrigatorios,
        erros_dos_valores, erros_do_trecho, erros_das_medidas, erros_da_prosodia,
    )
    erros = erros_de_quando(linha["quando"])
    for validador in validadores:
        erros += validador(linha)
    return erros


def serie_e_parte(pasta):
    pasta = os.path.abspath(pasta)
    achou = PASTA_DA_PARTE.match(os.path.basename(pasta))
    serie = os.path.basename(os.path.dirname(pasta))
    if not achou or not serie:
        return None, None
    return serie, int(achou.group(1))


def agora():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def montar(pasta, quem_e_o_que, dados):
    serie, parte = serie_e_parte(pasta)
    base = {"quando": agora(), "serie": serie, "parte": parte, **quem_e_o_que}
    linha = {**base, **dados}
    linha.setdefault("ferramenta", FERRAMENTA)
    return linha


def termina_sem_quebra(caminho):
    if not os.path.exists(caminho) or os.path.getsize(caminho) == 0:
        return False
    with open(caminho, "rb") as arquivo:
        arquivo.seek(-1, os.SEEK_END)
        return arquivo.read(1) != b"\n"


def anexar(pasta, linha):
    caminho = os.path.join(pasta, ARQUIVO)
    erros = validar(linha) or rodadas.erros(caminho, linha)
    if not erros and termina_sem_quebra(caminho):
        erros = [f"{caminho} não termina em quebra de linha: o registro só cresce, conserte o arquivo antes"]
    if erros:
        return erros
    texto = json.dumps(linha, ensure_ascii=False, separators=(", ", ": ")) + "\n"
    os.makedirs(pasta, exist_ok=True)
    descritor = os.open(caminho, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(descritor, texto.encode("utf-8"))
    finally:
        os.close(descritor)
    return []
