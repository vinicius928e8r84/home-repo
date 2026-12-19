import os

from scripts.video import fatias_corte

TRIO = 3
FOLGA_S = 0.12


def fatia(cortes, de, ate):
    return {"de": de, "ate": ate, "ini": cortes[de], "fim": cortes[ate]}


def trios(n):
    grupos = [[i, min(i + TRIO, n)] for i in range(0, n, TRIO)]
    if len(grupos) > 1 and grupos[-1][1] - grupos[-1][0] == 1:
        ultimo = grupos.pop()
        grupos[-1][1] = ultimo[1]
    return grupos


def blocos(frase):
    saida, inicio = [], 0
    for bloco in (frase.get("mapa") or {}).get("blocos") or []:
        saida.append([inicio, inicio + len(bloco.split())])
        inicio += len(bloco.split())
    return saida


def fatia_propria(frase, de, ate, sintese):
    texto = " ".join(frase["texto"].split()[de:ate])
    audio, duracao = sintese(texto)
    return {"de": de, "ate": ate, "ini": 0.0, "fim": duracao, "audio": audio}


def gerar(frase, limpos=None, sintese=None):
    cortes, n = frase["cortes"], len(frase["palavras"])
    limpos = set(range(n + 1)) if limpos is None else limpos

    def uma(de, ate):
        if (de in limpos and ate in limpos) or sintese is None:
            return fatia(cortes, de, ate)
        return fatia_propria(frase, de, ate, sintese)

    return {
        "palavra": [uma(i, i + 1) for i in range(n)],
        "trios": [uma(de, ate) for de, ate in trios(n)],
        "bloco": [uma(de, ate) for de, ate in blocos(frase)],
        "frase": [uma(0, n)],
        "fortes": [uma(i, i + 1) for i in frase.get("fortes") or [] if 0 <= i < n],
    }


def limpos_da_frase(frase, sinal):
    return set(range(len(frase["cortes"]))) - set(fatias_corte.cortes_em_voz(frase, sinal))


def refazer_cortes(frase, sinal):
    duracao = frase.get("duracao") or len(sinal[0]) / sinal[1]
    frase["cortes"] = fatias_corte.cortes_do_vao(frase, sinal, FOLGA_S, duracao)


def pode_refazer(frase, pasta):
    return bool(frase.get("whisper") and frase.get("palavras") and frase.get("audio") and os.path.isfile(os.path.join(pasta, frase["audio"])))
