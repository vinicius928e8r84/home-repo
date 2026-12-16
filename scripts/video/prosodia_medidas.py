import math

from statistics import median

from scripts.video import enfase, roteiro
from scripts.video.limiares import LIMIARES
from scripts.video.registro import simplificar

SEM_TOM = "a palavra ficou sem medida de tom"
SEM_PAUSA = "a frase tem um bloco só e foi dita sem pausa"
TOM_PALAVRAS_MINIMAS = LIMIARES["faixa_de_tom"]["palavras_minimas"]
MUDANCA_DO_FIM_ST = LIMIARES["contorno"]["mudanca_do_fim_st"]
PAUSAS = LIMIARES["pausas"]
SOBE = {"sobe", "pergunta"}
DESCE = {"desce", "lista", "contraste"}


def semitons(de_hz, para_hz):
    return 12 * math.log2(para_hz / de_hz)


def forte_da_palavra(casada, posicao):
    if posicao is None:
        return None
    return enfase.saiu_forte(casada.palavras, posicao)


def forte_na_ocorrencia(casada, inicio, tamanho):
    veredictos = [forte_da_palavra(casada, casada.posicoes[i]) for i in range(inicio, inicio + tamanho)]
    if False in veredictos:
        return False
    return None if None in veredictos else True


def forte_da_entrada(casada, formas_frase, texto):
    termo = roteiro.formas_do_texto(texto)
    ocorrencias = [forte_na_ocorrencia(casada, i, len(termo)) for i in roteiro.posicoes_do_termo(formas_frase, termo)]
    if True in ocorrencias:
        return True
    return False if False in ocorrencias else None


def fortes(casada, formas_frase, entradas):
    veredictos = [forte_da_entrada(casada, formas_frase, t) for t in entradas if isinstance(t, str)]
    avaliados = [v for v in veredictos if v is not None]
    if not avaliados:
        return None, "nenhuma palavra forte do mapa com vizinhas medidas na fala"
    return {"ok": sum(avaliados), "de": len(avaliados)}, None


def fins_de_bloco(blocos, n_palavras):
    tamanhos = [len(roteiro.formas_do_texto(b)) for b in blocos if isinstance(b, str)]
    if not tamanhos or sum(tamanhos) != n_palavras:
        return None
    fins, soma = set(), 0
    for tamanho in tamanhos[:-1]:
        soma += tamanho
        fins.add(soma - 1)
    return fins


def lacunas(palavras):
    return [b["inicio"] - a["fim"] for a, b in zip(palavras, palavras[1:])]


def trechos_de_fronteira(casada, fins):
    trechos = []
    for fim in sorted(fins):
        seguintes = [j for j in casada.posicoes[fim + 1:] if j is not None]
        if casada.posicoes[fim] is not None and seguintes:
            trechos.append(range(casada.posicoes[fim], seguintes[0]))
    return trechos


def pausa_marcada(folgas, referencia):
    piso = max(PAUSAS["entre_blocos_s"], PAUSAS["entre_blocos_vezes_a_de_dentro"] * referencia)
    return max(folgas) >= piso


def pausas(casada, blocos, n_palavras):
    fins = fins_de_bloco(blocos, n_palavras)
    if fins is None:
        return None, "os blocos do mapa não refazem a frase"
    folgas = lacunas(casada.palavras)
    trechos = trechos_de_fronteira(casada, fins)
    de_fronteira = {k for trecho in trechos for k in trecho}
    de_dentro = [g for k, g in enumerate(folgas) if k not in de_fronteira]
    referencia = median(de_dentro) if de_dentro else 0.0
    fora = sum(1 for g in de_dentro if g >= PAUSAS["dentro_do_bloco_s"])
    if not trechos and not fora:
        return None, SEM_PAUSA
    marcadas = sum(pausa_marcada([folgas[k] for k in trecho], referencia) for trecho in trechos)
    return {"n": len(trechos) + fora, "no_lugar": marcadas}, None


def faixa_de_tom(casada):
    tons = [p["tom_hz"] for p in casada.palavras if p.get("tom_hz")]
    if len(tons) < TOM_PALAVRAS_MINIMAS:
        return None, SEM_TOM
    return round(semitons(min(tons), max(tons)), 1), None


def sentido(mudanca):
    if mudanca >= MUDANCA_DO_FIM_ST:
        return "sobe"
    return "desce" if mudanca <= -MUDANCA_DO_FIM_ST else "plano"


def direcao_do_fim(casada):
    for palavra in reversed(casada.palavras[-2:]):
        if palavra.get("tom_ini_hz") and palavra.get("tom_fim_hz"):
            return sentido(semitons(palavra["tom_ini_hz"], palavra["tom_fim_hz"]))
    return None


def contorno(casada, entonacao):
    esperado = simplificar(entonacao or "")
    if esperado not in SOBE | DESCE:
        return None, "o mapa não diz a entonação do fim"
    direcao = direcao_do_fim(casada)
    if direcao is None:
        return None, "as duas últimas palavras ficaram sem medida de tom"
    return {"dito": direcao, "esperado": "sobe" if esperado in SOBE else "desce"}, None


def ritmo(casada):
    duracao = casada.palavras[-1]["fim"] - casada.palavras[0]["inicio"]
    if duracao <= 0:
        return None, "a frase não tem duração medida"
    return round(len(casada.palavras) / (duracao / 60)), None
