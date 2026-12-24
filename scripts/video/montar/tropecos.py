import re

from scripts.video.montar.base import mmss

TROPECOS = (
    ("hesitação", r"(?:u+h+|u+m+|erm+|hmm+)"),
    ("nome trocado (Claude Code)", r"cloud code"),
    ("construção quebrada", r"(?:i|you|we|they)'ve have"),
    ("construção quebrada", r"want to (?:a|an|the|every|each)"),
)


def _palavras(blocos):
    return [(b["ini"], w) for b in blocos for w in b["puro"].replace("’", "'").split()]


def _onde_comeca(palavras):
    posicao, comecos = 0, {}
    for i, (_, w) in enumerate(palavras):
        comecos[posicao] = i
        posicao += len(w) + 1
    return comecos


def achar(blocos):
    palavras = _palavras(blocos)
    texto, comecos, achados = " ".join(w for _, w in palavras), _onde_comeca(palavras), []
    for tipo, padrao in TROPECOS:
        for m in re.finditer(rf"(?<![\w'-]){padrao}(?![\w'-])", texto, re.IGNORECASE):
            i = comecos.get(m.start())
            if i is not None:
                achados.append((palavras[i][0], tipo, " ".join(w for _, w in palavras[max(0, i - 3):i + 6])))
    return sorted(achados)


def avisos(blocos):
    return [f"aviso: legenda em {mmss(t)}: {tipo}: “{trecho}”" for t, tipo, trecho in achar(blocos)]
