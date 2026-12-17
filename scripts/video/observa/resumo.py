import os
import re

from scripts.video import registro
from scripts.video.observa import dono, sessoes

PASTA = re.compile(r"^parte-(\d+)$")
SOMAS = ("sessoes", "tokens", "horas_ia", "custo_usd", "custo_brl", "cota_pct", "comentarios", "travas", "sem_preco")


def ler_partes(raiz_da_serie):
    partes = {}
    try:
        nomes = sorted(os.listdir(raiz_da_serie))
    except OSError:
        return partes
    for nome in nomes:
        achou = PASTA.match(nome)
        if achou:
            partes[int(achou.group(1))] = sessoes.ler_jsonl(os.path.join(raiz_da_serie, nome, registro.ARQUIVO))
    return partes


def problemas_da_sessao(linha):
    achados = []
    if linha.get("preco") != "desconhecido" and not isinstance(linha.get("custo_usd"), (int, float)):
        achados.append("sessão sem custo (e sem o preço marcado como desconhecido)")
    if not linha.get("etapa"):
        achados.append("sessão sem etapa")
    return achados


def problemas(partes):
    achados = []
    for numero, linhas in sorted(partes.items()):
        for posicao, linha in enumerate(linhas, 1):
            erros = registro.validar(linha)
            if linha.get("tipo") == "sessao":
                erros += problemas_da_sessao(linha)
            if linha.get("parte") != numero:
                erros.append(f"parte: a linha diz {linha.get('parte')!r} e está na pasta parte-{numero}")
            achados += [f"parte-{numero}, linha {posicao}: {e}" for e in erros]
    return achados


def vazia():
    return {campo: 0 for campo in SOMAS} | {"horas_dono": 0.0}


def somar_linha(etapa, linha):
    tipo = linha.get("tipo")
    if tipo == "sessao":
        etapa["sessoes"] += 1
        etapa["tokens"] += linha.get("tokens", 0)
        etapa["horas_ia"] += linha.get("horas", 0)
        etapa["custo_usd"] += linha.get("custo_usd", 0)
        etapa["custo_brl"] += linha.get("custo_brl", 0)
        etapa["cota_pct"] += linha.get("cota_7d_pct", 0)
        etapa["sem_preco"] += 1 if linha.get("preco") == "desconhecido" else 0
    if tipo == "comentario" and registro.simplificar(linha.get("nivel")) == "dono":
        etapa["comentarios"] += 1
    if tipo == "regra" and registro.simplificar(linha.get("destino")) == "trava":
        etapa["travas"] += 1


def minutos_prontos(linhas):
    versoes = [l for l in linhas if l.get("tipo") == "versao" and isinstance(l.get("duracao_s"), (int, float))]
    return round(max(versoes, key=lambda l: l["quando"])["duracao_s"] / 60, 2) if versoes else None


def total_da_parte(etapas):
    total = vazia()
    for etapa in etapas.values():
        for campo in total:
            total[campo] += etapa[campo]
    return total


def por_minuto(total, minutos):
    if not minutos:
        return {"custo_usd": None, "horas": None}
    return {"custo_usd": round(total["custo_usd"] / minutos, 4), "horas": round((total["horas_ia"] + total["horas_dono"]) / minutos, 3)}


def agregar(partes):
    resultado = {}
    for numero, linhas in sorted(partes.items()):
        etapas = {}
        for linha in linhas:
            somar_linha(etapas.setdefault(linha.get("etapa"), vazia()), linha)
        for nome, horas in dono.horas_por_etapa(linhas).items():
            etapas.setdefault(nome, vazia())["horas_dono"] = horas
        etapas.pop(None, None)
        total = total_da_parte(etapas)
        minutos = minutos_prontos(linhas)
        resultado[numero] = {"etapas": etapas, "total": total, "minutos_prontos": minutos, "por_minuto": por_minuto(total, minutos)}
    return resultado


def variacao(atual, anterior):
    if anterior in (None, 0) or atual is None:
        return None
    return round((atual - anterior) / anterior * 100, 1)


def comparar(agregado):
    comparacoes, numeros = {}, sorted(agregado)
    for antes, depois in zip(numeros, numeros[1:]):
        a, d = agregado[antes], agregado[depois]
        comparacoes[depois] = {
            "contra": antes,
            **{campo: variacao(d["total"][campo], a["total"][campo]) for campo in ("custo_usd", "tokens", "horas_ia", "horas_dono", "cota_pct", "comentarios", "travas")},
            "custo_por_min": variacao(d["por_minuto"]["custo_usd"], a["por_minuto"]["custo_usd"]),
            "horas_por_min": variacao(d["por_minuto"]["horas"], a["por_minuto"]["horas"]),
        }
    return comparacoes
