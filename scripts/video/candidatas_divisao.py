from scripts.video import candidatas_texto as texto
from scripts.video.candidatas_limiares import ACEITACAO, COBERTURA_MINIMA
from scripts.video.fala import FUNCIONAIS

PALAVRA_LONGA = 4


def melhor_frase(vocab, ditas):
    pontos = [(texto.peso_igual(vocab, previstas, ditas), i) for i, previstas in enumerate(vocab.frases)]
    melhor, i = max(pontos, key=lambda par: (par[0], -par[1]))
    necessario = ACEITACAO * min(vocab.peso_total(vocab.frases[i]), vocab.peso_total(ditas))
    return i if melhor >= necessario and melhor > 0 else None


def e_ancora(previstas, bloco):
    forma = previstas[bloco.a]
    return bloco.size >= 2 or (forma not in FUNCIONAIS and len(forma) >= PALAVRA_LONGA)


def faixa_da_frase(vocab, previstas, ditas):
    ancoras = [b for b in texto.blocos(previstas, ditas) if b.size and e_ancora(previstas, b)]
    if not ancoras:
        return 0, len(ditas)
    return min(b.b for b in ancoras), max(b.b + b.size for b in ancoras)


def e_frase_inteira(vocab, frase, palavras):
    previstas, ditas = vocab.frases[frase], vocab.formas_ditas(palavras)
    return texto.cobertura(vocab, previstas, ditas) >= COBERTURA_MINIMA and texto.fecha_a_frase(previstas, ditas)


def separar(vocab, resto, frase, ao_fim):
    if not resto:
        return [], []
    pedacos = dividir(vocab, resto)
    valem = {i for i, (f, p) in enumerate(pedacos) if f is not None and f != frase and e_frase_inteira(vocab, f, p)}
    if not valem:
        return [], resto
    corte = min(valem) if ao_fim else max(valem) + 1
    ficam, sobram = (pedacos[corte:], pedacos[:corte]) if ao_fim else (pedacos[:corte], pedacos[corte:])
    desvio = corte if ao_fim else 0
    ficam = [(f, p) if desvio + i in valem else (None, p) for i, (f, p) in enumerate(ficam)]
    return ficam, [palavra for _, p in sobram for palavra in p]


def dividir(vocab, palavras):
    ditas, posicoes = vocab.formas_e_posicoes(palavras)
    frase = melhor_frase(vocab, ditas)
    if frase is None:
        return [(None, palavras)]
    primeira, ultima = faixa_da_frase(vocab, vocab.frases[frase], ditas)
    ate, desde = posicoes[primeira], posicoes[ultima - 1] + 1
    antes, sobra_antes = separar(vocab, palavras[:ate], frase, False)
    depois, sobra_depois = separar(vocab, palavras[desde:], frase, True)
    miolo = list(sobra_antes) + palavras[ate:desde] + list(sobra_depois)
    return antes + [(frase, miolo)] + depois
