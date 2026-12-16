PAUSA_S = 0.7
SILENCIO_S = 10.0
ACEITACAO = 0.45
COBERTURA_MINIMA = 0.4
COMPLETA_PCT = 70
PESO_FUNCIONAL = 0.15
SEMELHANCA_MINIMA = 0.8
FOLGA_S = 0.05

DESCRICAO = {
    "PAUSA_S": "silêncio, em segundos, que separa dois trechos de fala; menos que isso a fala continua no mesmo trecho",
    "SILENCIO_S": "o maior intervalo, em segundos, entre dois trechos da mesma frase ainda inacabada para eles contarem como uma tentativa só",
    "ACEITACAO": "fração do peso (da frase ou do trecho, o menor) que o texto do trecho precisa ter igual para o trecho ser dessa frase",
    "COBERTURA_MINIMA": "fração do peso da frase que uma tentativa inteira precisa ter dito para entrar na lista; é também o mínimo (com o fim da frase dito) para separar uma frase colada em outra",
    "COMPLETA_PCT": "porcentagem do peso da frase dita que, com o fim da frase dito, faz a tentativa valer como completa (campo completa, no candidatas e no folhas)",
    "PESO_FUNCIONAL": "peso de palavras como the, is e of na comparação de texto; as outras pesam mais quanto mais raras no roteiro",
    "SEMELHANCA_MINIMA": "parecença mínima (0 a 1) para tratar uma palavra ouvida como a palavra do roteiro",
    "FOLGA_S": "folga, em segundos, ao pegar as palavras de uma tentativa pelo intervalo dela (usada pelo folhas)",
}


def todos():
    return {nome: globals()[nome] for nome in DESCRICAO}
