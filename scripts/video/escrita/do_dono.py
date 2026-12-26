import re

from scripts.video import roteiro_dados, voz_perfil, voz_texto
from scripts.video import voz_regras as limites
from scripts.video.escrita import diretrizes, medidas

GRUPO = {
    "en": re.compile(r"\b(?:(?:you )?(?<!bad )(?<!good )guys|you all|y'all|(?:some|all|most|many) of you|folks|viewers|(?:hey|hi|hello|what's up),? (?:everyone|everybody))\b", re.I),
    "pt": re.compile(r"\b(?:vocês|galera|(?:oi|olá|fala|e aí),? (?:pessoal|gente))\b", re.I),
}
UMA_PESSOA = {"en": "fale com uma pessoa só: “you”, “your”", "pt": "fale com uma pessoa só: “você”, “seu”"}
CONSELHO = {
    "en": re.compile(r"^(?:so |and |but )?you (?:can(?:'t|not)?|should(?:n't)?|need to|must|have to)\b", re.I),
    "pt": re.compile(r"^(?:e |mas |então )?você (?:não )?(?:pode|consegue|deve|precisa|tem que)\b", re.I),
}
DETALHES = (
    (re.compile(r"\b[a-z][\w-]*\.(?:js|jsx|ts|tsx|mjs|cjs|py|json|ya?ml|css|html|sh)\b"), "nome de arquivo"),
    (re.compile(r"\b(?:lines?|linhas?) \d+\b", re.I), "número de linha"),
    (re.compile(r"\b[\w.]+\(\)"), "nome de função"),
)
NAO_DIRIA = {
    "en": re.compile(r"\b(?:the |a )?funny (?:part|thing)\b|\bcomes the fun part\b|\bone (?:more|last) warning\b|\bmatters more than (?:anything|everything)\b|\bit's that simple\b", re.I),
    "pt": re.compile(r"\b(?:a parte|o mais) (?:engraçad[ao]|divertid[ao])\b|\b(?:só )?mais um aviso\b|\bimporta mais (?:do )?que tudo\b|\bé simples assim\b", re.I),
}
AO_VIVO = {
    "en": re.compile(r"\blet's (?:build|create|make|write)\b.*\b(?:right now|now|together|live)\b", re.I),
    "pt": re.compile(r"\bvamos (?:criar|construir|fazer|escrever)\b.*\b(?:agora|juntos|ao vivo)\b", re.I),
}
RELEMBRA = {"en": re.compile(r"^(?:so |and |now |okay,? )?(?:do you )?remember\b(?!,)", re.I), "pt": re.compile(r"^(?:e |então |agora )?(?:você )?lembra\b(?!,)", re.I)}
EMAIL = {
    "en": re.compile(r"\b(?:leave|drop|give|enter|type|put)\b(?: \w+){0,2} e-?mail\b", re.I),
    "pt": re.compile(r"\b(?:deix\w+|coloc\w+|d[áê]|bot\w+)\b(?: \w+){0,2} e-?mail\b", re.I),
}
COMENTARIO_VAGO = {
    "en": re.compile(r"\b(?:put(?:ting)?|leav(?:e|ing)|drop(?:ping)?|shar(?:e|ing)|writ(?:e|ing)) (?:(?:it|them|yours)(?: \w+)?|that|this|one) (?:in|on) the comments?\b|\bcomment (?:below|down below)\b(?=[.!]|$)", re.I),
    "pt": re.compile(r"\b(?:coloc\w+|deix\w+|bot\w+|escrev\w+)(?: (?:isso|ele|ela|aí|o seu|a sua))? nos comentários\b(?=[.!]|$| agora)|\bcoment[ae] (?:aqui )?embaixo\b(?=[.!]|$)", re.I),
}
PARTICIPIO = "broken|written|deleted|changed|fixed|tested|built|made|published|rewritten|removed|put|added"
SOFRIDA = re.compile(rf"\bgot (?:{PARTICIPIO})\b|\bhad (?:\w+ ){{1,3}}(?:{PARTICIPIO})\b(?=[.,]|$| (?:in|into|on|to|by)\b)", re.I)
PERGUNTA_SECA = re.compile(r"\?[\"'”’]?\s+(?:none|no|nope|zero|nothing|yes|yep|nenhum|nenhuma|não|nada|sim)\b", re.I)
LADO_DA_TELA = re.compile(r"\bboth sides\b|\bon the (?:left|right)(?: side)?,? (?:it|they)\b|\b(?:left|right) side tells\b", re.I)
SO_COM_IN_THE = {"first part", "second part", "last part", "in the last part"}
DE_PARTES = "|".join(re.escape(p) for p in roteiro_dados.DADOS["partes"] if p not in SO_COM_IN_THE)
PARTES = re.compile(rf"\b(?:{DE_PARTES}|end of this part|in (?:this|the (?:first|second|last)) part(?! of\b))\b", re.I)
LINHA = re.compile(r"linha (\d+)$")
CAPITULO = re.compile(r"\d+:\d\d\b")
COM_VERBO = re.compile(r"\b(?:is|are|was|were|am|do|does|did|can|could|will|would|should|has|have|had|\w+'(?:s|re|ll|ve|d|t)|é|são|foi|foram|tem|têm|pode|vai|está|tá)\b", re.I)


def uma_pessoa(frase, idioma):
    achado = GRUPO[idioma].search(frase)
    if achado:
        yield f"fala com um grupo: “{achado.group()}”", UMA_PESSOA[idioma]


def primeira_linha(frases, idioma):
    abre = " ".join(f.texto for f in frases if f.onde == frases[0].onde)
    if not diretrizes.COM_QUEM_LE[idioma].search(abre):
        yield 0, "a primeira linha não fala com quem lê", "abra pelo que está acontecendo com a pessoa: “your agent”, “your tests”"
    elif CONSELHO[idioma].search(abre) and "?" not in abre:
        yield 0, "a primeira linha dá uma lei geral, e serve para qualquer um", "troque o conselho pelo que está acontecendo com a pessoa agora, ou pelo que ele viveu"


def detalhe_de_codigo(frase, _idioma):
    achados = [f"{nome} “{m.group()}”" for padrao, nome in DETALHES for m in padrao.finditer(frase)]
    if achados:
        yield "detalhe de código na fala: " + ", ".join(achados), "diga em palavras comuns o que a coisa faz; o nome fica na tela"


def dois_pontos(frase, _idioma):
    if re.search(r"\w: ", frase):
        yield "dois-pontos na fala", "ligue as duas partes como numa conversa: “which is”, “so”, “that means”"


def nao_diria(frase, idioma):
    achado = NAO_DIRIA[idioma].search(frase)
    if achado:
        yield f"anuncia em vez de dizer: “{achado.group()}”", "tire o anúncio e vá direto ao fato"


def ao_vivo(frase, idioma):
    if AO_VIVO[idioma].search(frase):
        yield "diz que cria a coisa ao vivo", "diga o que a coisa faz, sem prometer a gravação dela"


def relembrar(frase, idioma):
    tamanho = len(medidas.palavras(frase))
    if RELEMBRA[idioma].search(frase) and tamanho > limites.ESCRITA_RELEMBRAR_ATE:
        yield f"relembra e explica de novo ({tamanho} palavras)", "cite só o nome e siga: “Remember the recipe?”"


def pede_email(frase, idioma):
    if EMAIL[idioma].search(frase):
        yield "pede o email na fala", "diga só que o link está na descrição; a página pede o email"


def comentario_vago(frase, idioma):
    achado = COMENTARIO_VAGO[idioma].search(frase)
    if achado:
        yield f"convite sem dizer o que comentar: “{achado.group()}”", "diga a coisa: “Write your … in the comments”"


def voz_sofrida(frase, idioma):
    achado = SOFRIDA.search(frase) if idioma == "en" else None
    if achado:
        yield f"esconde quem fez: “{achado.group()}”", "comece por quem fez: “I …” ou “My agent …”"


def da_voz(conferir):
    def acusar(frase, idioma):
        for achado in conferir("", frase) if idioma == "en" else ():
            yield achado.detalhe.removesuffix(f": {frase}"), "diga como ele fala; se a palavra é o assunto do texto, aceite na linha com escrita-ok e o motivo"

    return acusar


nunca_diria, contracao, apresentacao, termo_fixo = map(da_voz, (voz_texto.nunca_diria, voz_texto.contracao, voz_texto.apresentacao, voz_perfil.trocas))


def um_video_so(frase, idioma):
    achado = PARTES.search(frase) if idioma == "en" else None
    if achado:
        yield f"a fala cita uma parte: “{achado.group()}”", "o vídeo é um só: diga o que a pessoa vai conseguir fazer"


def lado_da_tela(frase, idioma):
    achado = LADO_DA_TELA.search(frase) if idioma == "en" else None
    if achado:
        yield f"o lado da tela faz a ação: “{achado.group()}”", "diga quem fez e o que aconteceu: “The oven refused it, so …”"


def ponto_final(frases, _idioma):
    for n, frase in enumerate(frases):
        fecha_a_linha = n == len(frases) - 1 or frases[n + 1].onde != frase.onde
        if fecha_a_linha and re.search(r"(?<!\.)\.[\"'”’)]*$", frase.texto):
            yield n, "linha de post com ponto final", "tire o ponto"


def pergunta_seca(frases, _idioma):
    for n, (pergunta, resposta) in enumerate(zip(frases, frases[1:], strict=False)):
        if PERGUNTA_SECA.search(f"{pergunta} {resposta}") and pergunta.endswith("?") and not COM_VERBO.search(pergunta):
            yield n, "pergunta sem verbo com resposta seca logo depois", "vire uma frase só: “The other ones don't …”"


def fragmentos(frases, _idioma):
    curtos = [len(medidas.palavras(f)) <= limites.ESCRITA_FRAGMENTO_ATE and not COM_VERBO.search(f) for f in frases]
    for n in range(1, len(frases)):
        if curtos[n - 1] and curtos[n] and not (n > 1 and curtos[n - 2]):
            yield n, f"fragmentos seguidos: “{frases[n - 1]} {frases[n]}”", "ligue numa frase só, com “so”, “and”, “with” ou “because”"


def bloco_curto(frases, _idioma):
    achadas = [(n, LINHA.search(f.onde)) for n, f in enumerate(frases) if not CAPITULO.match(f.texto)]
    primeira = {}
    for n, achado in achadas:
        if achado:
            primeira.setdefault(int(achado[1]), n)
    limite = limites.ESCRITA_LINHAS_POR_BLOCO
    for linha, n in primeira.items():
        seguidas = all(linha - volta in primeira for volta in range(1, limite + 1))
        if seguidas and linha - limite - 1 not in primeira:
            yield n, f"bloco com mais de {limite} linhas", "abra uma linha em branco antes desta"
