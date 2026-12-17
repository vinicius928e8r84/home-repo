from scripts.video import roteiro_termos
from scripts.video.roteiro_termos import Achado

TERMOS_NOVOS_POR_PONTO = 1


def novos_por_ponto(cenas, entradas):
    ordem = roteiro_termos.frases_em_ordem(cenas)
    novos = {}
    for entrada in entradas:
        if entrada.get("ja_explicado") is True:
            continue
        uso = roteiro_termos.primeiro_uso(ordem, roteiro_termos.formas_do_termo(entrada), roteiro_termos.definicoes_de(entradas, entrada))
        if uso is not None:
            novos.setdefault(ordem[uso][1], []).append(entrada["termo"])
    return [
        Achado(onde, "passo-novo", f"{len(termos)} termos novos de uma vez ({', '.join(termos)}); o dono mostra só o próximo passo, no máximo {TERMOS_NOVOS_POR_PONTO} por ponto")
        for onde, termos in novos.items()
        if len(termos) > TERMOS_NOVOS_POR_PONTO
    ]
