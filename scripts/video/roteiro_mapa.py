import json
import re

from scripts import pessoal
from scripts.video.roteiro_cenas import frases_de, frases_do_texto
from scripts.video.roteiro_termos import Achado, contem

MAPA_PADRAO = "videos/serie/mapas/parte-1-cena-9.json"
UNIDADES = {
    palavra: valor
    for valor, palavra in enumerate("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 1)
}
DEZENAS = {palavra: valor * 10 for valor, palavra in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
FIM_FALSO = re.compile(
    r"\b(?:one (?:thing|step|piece) (?:left|to go|remaining)|(?:the )?(?:last|final) (?:step|thing|piece)|"
    r"(?:almost|nearly) (?:done|there|finished)|just one (?:more )?step)\b",
    re.IGNORECASE,
)
PASSO_DITO = re.compile(r"\bstep (?P<n>\d+|(?:%s)(?:[- ](?:%s))?)\b" % ("|".join((*DEZENAS, *UNIDADES)), "|".join(UNIDADES)), re.IGNORECASE)
PROXIMO_DITO = re.compile(r"\bnext step\b[^.?!:]*?(?:\bis\b|\bwill be\b|:)\s*(?P<alvo>[^.?!]+)", re.IGNORECASE)
PROXIMO_NA_TELA = re.compile(r"\bnext:\s*(?P<alvo>[^“”\"]+)", re.IGNORECASE)
ANUNCIO = re.compile(r"\bnext\b", re.IGNORECASE)
SUFIXOS = ("ing", "ed", "es", "s", "e")
LETRAS_MINIMAS = 4


def numero_dito(texto):
    texto = texto.lower()
    if texto.isdigit():
        return int(texto)
    return sum(DEZENAS.get(p) or UNIDADES[p] for p in re.split(r"[- ]", texto))


def mapa_padrao():
    return str(pessoal.caminho(MAPA_PADRAO))


def ler_passos(caminho=None):
    with open(caminho or mapa_padrao(), encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    passos = []
    for passo in dados["passos"]:
        for peca in passo.get("pecas", []):
            if peca.get("tipo") == "texto":
                passos.append({"titulo": peca["texto"], "termos": list(passo.get("termos", []))})
    return passos


def radical(palavra):
    for sufixo in SUFIXOS:
        if palavra.endswith(sufixo) and len(palavra) - len(sufixo) >= 3:
            return palavra[:-len(sufixo)]
    return palavra


def radicais(texto):
    return {radical(p) for p in re.findall(r"[a-z]+", texto.lower()) if len(p) >= LETRAS_MINIMAS}


def passo_da_tela(passos, tela):
    achou = PROXIMO_NA_TELA.search(tela or "")
    if not achou:
        return None
    alvo = radicais(achou.group("alvo"))
    return next((n - 1 for n, p in enumerate(passos, 1) if radicais(p["titulo"]) and radicais(p["titulo"]) <= alvo and n > 1), None)


def passo_atual(cena, passos, explicito=None):
    if explicito:
        return explicito
    achou = PASSO_DITO.search(" ".join(frase for _onde, frase in frases_de([cena])))
    if achou:
        return numero_dito(achou.group("n"))
    return next((n for n in (passo_da_tela(passos, t) for t in cena.meta) if n), None)


def frases_da_cena(cena):
    return [(onde, frase) for onde, texto in frases_de([cena]) for frase in frases_do_texto(texto)]


def posicao_no_mapa(cena, passos, atual):
    achados = []
    falta = len(passos) - atual if atual else None
    for onde, frase in frases_da_cena(cena):
        achou = FIM_FALSO.search(frase)
        if achou and falta is None and cena.fecho:
            achados.append(Achado(onde, "posicao-no-mapa", f"'{achou.group(0)}': a cena não diz em que passo do mapa está (step N) e não recebeu --passo, então não dá para saber se falta mais de um: {frase}"))
        elif achou and falta is not None and falta > 1:
            achados.append(Achado(onde, "posicao-no-mapa", f"'{achou.group(0)}' com {falta} passos do mapa depois do passo {atual}: diga onde está (only halfway there, the next step on the map is ...): {frase}"))
    return achados


def proximo_passo(cena, passos, atual):
    if not atual or atual >= len(passos):
        return []
    real = passos[atual]["titulo"]
    achados = []
    for onde, frase in frases_da_cena(cena):
        achou = PROXIMO_DITO.search(frase)
        if achou and not radicais(real) <= radicais(achou.group("alvo")):
            achados.append(Achado(onde, "proximo-passo-errado", f"o próximo passo do mapa depois do passo {atual} é '{real}', e a fala diz '{achou.group('alvo').strip()}': {frase}"))
    return achados


def fecho_nomeia(cena, passos, atual):
    if not atual or atual >= len(passos) or not cena.pontos:
        return []
    ultimo = cena.pontos[-1]
    proximo = passos[atual]
    if not ANUNCIO.search(" ".join((*ultimo.frases, *ultimo.meta, *cena.meta))):
        return []
    falam = " ".join(ultimo.frases)
    faltam = [t for t in proximo["termos"] if not contem(falam, [t])]
    onde = ultimo.ids[-1] if ultimo.ids else ultimo.onde
    return [Achado(onde, "fecho-sem-o-proximo", f"o fecho anuncia o passo {atual + 1} do mapa ('{proximo['titulo']}') e não diz {', '.join(faltam)}; os termos do passo são {', '.join(proximo['termos'])}")] if faltam else []


def conferir(cenas, passos, explicito=None):
    achados = []
    for cena in cenas:
        atual = passo_atual(cena, passos, explicito)
        achados += posicao_no_mapa(cena, passos, atual) + proximo_passo(cena, passos, atual) + fecho_nomeia(cena, passos, atual)
    return achados
