import glob
import json
import os
from collections import Counter

from scripts.video import roteiro
from scripts.video.ensaio import config

PADROES = ("sentence stress", "final consonants", "vowel precision", "grammatical endings", "pitch variation")
DA_TROCA = {"consoante_final": "final consonants", "vogal": "vowel precision", "terminacao": "grammatical endings"}


def linhas_da_serie(pasta_da_parte):
    serie = os.path.dirname(os.path.abspath(pasta_da_parte))
    linhas = []
    for caminho in sorted(glob.glob(os.path.join(serie, "parte-*", "registro.jsonl"))):
        with open(caminho, encoding="utf-8") as arquivo:
            linhas += [json.loads(t) for t in arquivo if t.strip().startswith("{")]
    return linhas[-config.LIMIARES["ordem"]["linhas_lidas"]:]


def trocas_da_linha(medidas):
    trocas = medidas.get("trocas") or {}
    achados = []
    for categoria, padrao in DA_TROCA.items():
        achados += [(padrao, t["roteiro"]) for t in trocas.get(categoria) or [] if isinstance(t, dict)]
    return achados


def termos_da_linha(medidas):
    achados = []
    for termo, ouvido in (medidas.get("termos") or {}).items():
        formas = roteiro.formas_do_texto(termo)
        ouvidas = roteiro.formas_do_texto(ouvido or "")
        if formas and ouvidas != formas and ouvidas:
            achados.append((DA_TROCA.get(roteiro.categoria_da_troca(formas[0], ouvidas[0]), "vowel precision"), termo))
    return achados


def erros_da_linha(linha):
    medidas = linha.get("medidas") if isinstance(linha.get("medidas"), dict) else {}
    achados = trocas_da_linha(medidas) + termos_da_linha(medidas)
    if isinstance(medidas.get("gramatica"), (int, float)) and medidas["gramatica"] > 0:
        achados.append(("grammatical endings", None))
    enfase = medidas.get("enfase_pct")
    if isinstance(enfase, (int, float)) and enfase < 100:
        achados.append(("sentence stress", None))
    faixa = medidas.get("tom_faixa_st")
    if isinstance(faixa, (int, float)) and faixa < config.LIMIARES["ordem"]["tom_faixa_baixa_st"]:
        achados.append(("pitch variation", None))
    return achados


def contar(linhas):
    padroes, palavras = Counter(), Counter()
    for linha in linhas:
        if linha.get("etapa") not in ("gravacao", "ensaio", "takes"):
            continue
        for padrao, palavra in erros_da_linha(linha):
            padroes[padrao] += 1
            if palavra:
                palavras[" ".join(roteiro.formas_do_texto(palavra))] += 1
    return padroes, palavras


def pontos_do_trecho(frases, palavras):
    formas = {f for frase in frases for f in roteiro.formas_do_texto(frase)}
    return sum(n for palavra, n in palavras.items() if palavra in formas)


def ordenar(trechos, linhas):
    padroes, palavras = contar(linhas)
    pontos = {t["id"]: pontos_do_trecho([f["texto"] for f in t["jeitos"]["neutra"]["frases"]], palavras) for t in trechos}
    ordem = sorted((t["id"] for t in trechos), key=lambda i: -pontos[i])
    return {
        "padroes": [{"padrao": p, "erros": padroes.get(p, 0)} for p in sorted(PADROES, key=lambda p: -padroes.get(p, 0))],
        "palavras": [{"palavra": p, "erros": n} for p, n in palavras.most_common(8)],
        "trechos": ordem, "pontos": pontos,
        "sem_historico": not padroes,
    }
