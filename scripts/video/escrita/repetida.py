import re

from scripts.video import voz_regras as limites
from scripts.video.escrita import medidas

SEM_CONTEUDO = {
    "en": frozenset((
        "a an the and or but so if then than that this these those there here it its it's is are was were be been being am do does did done have has had having i you he she we they me him her us them my your his our their "
        "of to in on at by for from with without into onto over under up down out off about as not no yes can could will would should may might must just very really also too only when what which who whom how why where while because "
        "one two all any each every some more most other same now still again get gets got let like okay right you're i'm we're they're that's there's don't doesn't can't isn't"
    ).split()),
    "pt": frozenset((
        "a o as os um uma uns umas e ou mas se então que de do da dos das em no na nos nas por pelo pela pelos pelas para pra com sem sobre entre até ao aos à às isso isto esse essa esses essas este esta estes estas aquele aquela "
        "ele ela eles elas você vocês eu nós me te lhe seu sua seus suas meu minha é são foi foram era ser está estão estar tem têm ter há não sim só já também mais menos muito cada todo toda todos todas outro outra outros outras "
        "quando como onde quem qual quais porque pois ainda agora depois antes aqui ali lá mesmo mesma vai vão pode podem fica ficam faz fazem num numa dele dela deles delas"
    ).split()),
}
FINAL = {"en": re.compile(r"(?:ing|ed|es|s|ly)$"), "pt": re.compile(r"(?:mente|ções|ção|ando|endo|indo|aram|eram|iram|ados|adas|ado|ada|ar|er|ir|ou|am|em|as|os|es|a|o|e|s)$")}
RAIZ_MINIMA = 3


def raiz(palavra, idioma):
    curta = FINAL[idioma].sub("", palavra)
    return curta if len(curta) >= RAIZ_MINIMA else palavra


def conteudo(frase, idioma):
    formas = (p.lower().replace("’", "'") for p in medidas.palavras(frase))
    return frozenset(raiz(p, idioma) for p in formas if p not in SEM_CONTEUDO[idioma] and len(p) > 1)


def _parecida(nova, velha):
    comuns = len(nova & velha)
    return comuns >= limites.ESCRITA_REPETIDA_PALAVRAS and comuns / len(nova) >= limites.ESCRITA_REPETIDA_PARTE and comuns / len(velha) >= limites.ESCRITA_REPETIDA_PARTE_DA_ANTIGA


def pares(frases, idioma):
    vistas = []
    for n, frase in enumerate(frases):
        nova = conteudo(frase, idioma)
        velha = next((i for i, antes in vistas if _parecida(nova, antes)), None)
        if velha is not None:
            yield n, velha
        elif nova:
            vistas.append((n, nova))
