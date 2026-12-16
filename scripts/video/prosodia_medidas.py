import math

from scripts.video import enfase, roteiro
from scripts.video.fala import PAUSA_MINIMA_S
from scripts.video.registro import simplificar

SEM_TOM = "a palavra ficou sem medida de tom"
SEM_PAUSA = "nenhuma pausa de meio segundo na frase"
TOM_PALAVRAS_MINIMAS = 3
MUDANCA_DO_FIM_ST = 1.0
SOBE = {"sobe", "pergunta"}
DESCE = {"desce", "lista", "contraste"}


def semitons(de_hz, para_hz):
    return 12 * math.log2(para_hz / de_hz)


def forte_da_palavra(casada, posicao):
    if posicao is None:
        return None
    return enfase.saiu_forte(casada.palavras[posicao], enfase.vizinhas(casada.palavras, posicao))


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


def frase_antes_de_cada_palavra(casada):
    achada = {j: i for i, j in enumerate(casada.posicoes) if j is not None}
    atual, antes = None, []
    for j in range(len(casada.palavras)):
        atual = achada.get(j, atual)
        antes.append(atual)
    return antes


def pausas(casada, blocos, n_palavras):
    fins = fins_de_bloco(blocos, n_palavras)
    if fins is None:
        return None, "os blocos do mapa não refazem a frase"
    antes = frase_antes_de_cada_palavra(casada)
    pares = zip(casada.palavras, casada.palavras[1:], antes)
    caidas = [i for a, b, i in pares if b["inicio"] - a["fim"] >= PAUSA_MINIMA_S]
    if not caidas:
        return None, SEM_PAUSA
    return {"n": len(caidas), "no_lugar": sum(1 for i in caidas if i in fins)}, None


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
