from scripts.video import candidatas_texto as texto
from scripts.video.candidatas import trechos_de_fala
from scripts.video.candidatas_divisao import dividir
from scripts.video.candidatas_entrada import palavra_da_transcricao
from scripts.video.fala import FUNCIONAIS

REPETICAO_DA_FRASE_PCT = 50


def vocabulario(frases):
    return texto.Vocabulario([frase for _, frase in frases])


def palavras_da_gravacao(brutas):
    return [palavra_da_transcricao(p) for p in brutas]


def fala_solta(parte, anterior, cenas):
    return {
        "de": parte[0]["inicio"],
        "ate": parte[-1]["fim"],
        "texto": " ".join(p["palavra"] for p in parte),
        "palavras": len(parte),
        "tempos": [[p["inicio"], p["fim"], p["palavra"]] for p in parte],
        "depois_da_frase": None if anterior is None else anterior + 1,
        "cena": None if anterior is None else cenas[anterior],
    }


def palavras_da_frase(vocab, frase, palavras):
    ditas, posicoes = vocab.formas_e_posicoes(palavras)
    cobertas = set()
    for b in texto.blocos(vocab.frases[frase], ditas):
        if b.size >= 2 or (b.size == 1 and vocab.frases[frase][b.a] not in FUNCIONAIS):
            cobertas.update(posicoes[b.b + k] for k in range(b.size))
    return cobertas


def e_repeticao(vocab, frase, palavras):
    formas = [f for f in vocab.formas_ditas(palavras) if f not in FUNCIONAIS]
    if not formas:
        return True
    da_frase = sum(1 for f in formas if f in vocab.frases[frase])
    return 100 * da_frase >= REPETICAO_DA_FRASE_PCT * len(formas)


def sobras_da_frase(vocab, frase, palavras, minimo):
    cobertas = palavras_da_frase(vocab, frase, palavras)
    sobras, corrida = [], []
    for i, palavra in enumerate(palavras):
        if i in cobertas:
            if corrida:
                sobras.append((corrida, i - len(corrida) > min(cobertas)))
            corrida = []
        else:
            corrida.append(palavra)
    if corrida:
        sobras.append((corrida, True))
    return [(c, depois) for c, depois in sobras if len(c) >= minimo and not e_repeticao(vocab, frase, c)]


def soltas_do_pedaco(contexto, frase, parte, anterior):
    vocab, cenas, minimo = contexto
    if frase is None:
        return [fala_solta(parte, anterior, cenas)] if len(parte) >= minimo else []
    return [fala_solta(corrida, frase if depois else anterior, cenas) for corrida, depois in sobras_da_frase(vocab, frase, parte, minimo)]


def listar(vocab, cenas, palavras, minimo):
    achadas, anterior = [], None
    for trecho in trechos_de_fala(palavras):
        for frase, parte in dividir(vocab, trecho):
            achadas += soltas_do_pedaco((vocab, cenas, minimo), frase, parte, anterior)
            anterior = frase if frase is not None else anterior
    return achadas
