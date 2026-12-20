import math
import re
from collections import Counter
from difflib import SequenceMatcher, get_close_matches

from scripts.video.candidatas_limiares import PESO_FUNCIONAL, SEMELHANCA_MINIMA
from scripts.video.fala import FUNCIONAIS, normalizar
from scripts.video.roteiro_dados import DADOS

CONTRACOES = {"can't": ("can", "not"), "won't": ("will", "not")}
SUFIXOS = {"'ll": "will", "'re": "are", "'ve": "have", "n't": "not", "'m": "am", "'s": "is", "'d": "would"}
TAMANHO_MINIMO_DA_PARECENCA = 4
FRASE_CURTA = 3
FOLGA_DO_FIM = 1
HOMOFONOS = {dita: certa for certa, ditas in DADOS.get("homofonos", {}).items() for dita in ditas}


def radical(forma):
    if len(forma) > 4 and forma.endswith("ies"):
        return forma[:-3] + "y"
    if len(forma) > 3 and forma.endswith("s") and not forma.endswith("ss"):
        return forma[:-1]
    return forma


def desdobrar(forma):
    if forma in CONTRACOES:
        return list(CONTRACOES[forma])
    for sufixo, palavra in SUFIXOS.items():
        if forma.endswith(sufixo) and len(forma) > len(sufixo):
            return [forma[: -len(sufixo)], palavra]
    return [forma]


def formas_simples(texto):
    achadas = (normalizar(p) for p in re.findall(r"[\w'’-]+", texto))
    return [radical(parte) for forma in achadas if forma for parte in desdobrar(forma)]


class Vocabulario:
    def __init__(self, textos_das_frases):
        self.textos = list(textos_das_frases)
        self.frases = [formas_simples(t) for t in self.textos]
        self.conhecidas = sorted({f for frase in self.frases for f in frase if len(f) >= TAMANHO_MINIMO_DA_PARECENCA})
        self.documentos = Counter(f for frase in self.frases for f in set(frase))
        self.frases_com_a_forma = {f for frase in self.frases for f in frase}
        self.total = len(self.frases)
        self.cache = {}

    def peso(self, forma):
        if forma in FUNCIONAIS:
            return PESO_FUNCIONAL
        return math.log(1 + self.total / self.documentos.get(forma, 1))

    def peso_total(self, formas):
        return sum(self.peso(f) for f in formas)

    def parecida(self, forma):
        if forma not in self.cache:
            achadas = [HOMOFONOS[forma]] if HOMOFONOS.get(forma) in self.frases_com_a_forma else []
            if not achadas and len(forma) >= TAMANHO_MINIMO_DA_PARECENCA and forma not in self.conhecidas:
                achadas = get_close_matches(forma, self.conhecidas, n=1, cutoff=SEMELHANCA_MINIMA)
            self.cache[forma] = achadas[0] if achadas else forma
        return self.cache[forma]

    def formas_ditas(self, palavras):
        return self.formas_e_posicoes(palavras)[0]

    def formas_e_posicoes(self, palavras):
        formas, posicoes = [], []
        for i, p in enumerate(palavras):
            achadas = [self.parecida(f) for f in formas_simples(p["palavra"])]
            formas += achadas
            posicoes += [i] * len(achadas)
        return formas, posicoes


def blocos(previstas, ditas):
    return SequenceMatcher(None, previstas, ditas, autojunk=False).get_matching_blocks()


def peso_igual(vocab, previstas, ditas):
    return sum(vocab.peso(previstas[b.a + k]) for b in blocos(previstas, ditas) for k in range(b.size))


def cobertura(vocab, previstas, ditas):
    total = vocab.peso_total(previstas)
    return peso_igual(vocab, previstas, ditas) / total if total else 0.0


def fecha_a_frase(previstas, ditas):
    minimo = 1 if len(previstas) <= FRASE_CURTA else 2
    folga = FOLGA_DO_FIM if len(previstas) > FRASE_CURTA else 0
    return any(b.size >= minimo and b.a + b.size >= len(previstas) - folga for b in blocos(previstas, ditas))
