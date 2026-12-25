import re

from scripts.video.voz_perfil_dados import PERFIL

CONECTIVOS = frozenset({
    "so", "and", "then", "because", "but", "okay", "now", "right", "when", "if", "first", "before", "today", "remember",
})
SEPARADORES_DE_FOLEGO = r"[,.?:]| (?=(?:and|so|because|but|then) )"
NUNCA_DIRIA = (
    "iphone", "please", "thank you", "thanks", "i'd love", "excited", "autopilot",
    "replace your engineers", "leverage", "unlock", "game-changer", "revolutionize", "seamless", "robust", "supercharge",
    "cutting-edge", "10x", "thrilled", "here's what i learned", "let that sink in", "read that again",
    "it's worth noting", "arguably", "one might say", "furthermore", "moreover", "crux", "table stakes", "north star",
    "low-hanging", "insane", "huge", "hey", "hello", "hope this helps", "prompt engineering", "chief", "lavish",
    "wayfinder", "crew", "worker", "haha", "lol",
)
SINAIS_PROIBIDOS = "!;#—–()"
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF]")
FRASE_TELEGRAFICA_ATE = 4
FOLEGO_MAXIMO = PERFIL["fala"]["sem_pausa"]["p90"]
LISTA_FALADA_ATE = 3
PICADA_ATE = 8
PICADA_SEGUIDAS = 3
PICADA_DA_CENA = 0.30

NEGACOES = {
    "do not": "don't", "does not": "doesn't", "did not": "didn't", "is not": "isn't", "are not": "aren't",
    "was not": "wasn't", "were not": "weren't", "have not": "haven't", "has not": "hasn't", "had not": "hadn't",
    "will not": "won't", "would not": "wouldn't", "could not": "couldn't", "should not": "shouldn't",
    "can not": "can't", "cannot": "can't",
}
AFIRMACOES = {
    "he is": "he's", "she is": "she's", "you are": "you're", "we are": "we're", "they are": "they're", "i am": "I'm",
    "you will": "you'll", "i will": "I'll", "we will": "we'll", "they will": "they'll", "let us": "let's",
}
AFIRMACOES_NO_COMECO_DA_ORACAO = {
    "it is": "it's", "that is": "that's", "there is": "there's", "here is": "here's", "what is": "what's",
    "who is": "who's",
}
COMECO_DE_ORACAO = r"(?:^|[,.:;?!]\s*|(?<![a-z'])(?:and|but|so|because|when|then|if|okay|now|or)\s+)"

ENTONACOES = frozenset({"desce", "sobe", "pergunta", "lista", "contraste"})
INTENCOES = frozenset({"segura", "conversacional", "expressiva", "empolgada", "ironica"})

PPM_MINIMO = 150
PPM_MAXIMO = 165
VOCE = re.compile(r"(?<![a-z'])you(?:'re|'ll|'ve|'d|r|rs|rself)?(?![a-z'])", re.IGNORECASE)
CARA_DE_APRESENTACAO = (
    "in this video", "in this section", "in today's video", "as you can see", "as we can see", "as mentioned",
    "welcome to", "let us", "let's dive", "dive into", "in order to", "it is important to", "it is worth",
    "in conclusion", "to summarize", "firstly", "secondly", "thirdly", "additionally", "therefore", "thus", "hence",
    "however", "utilize", "regarding", "the purpose of", "we will explore", "we will see", "we will discuss",
    "moving on", "without further ado",
)

LINHA_DA_FAIXA = 60
LINHAS_DA_FAIXA = 6
LINHAS_MINIMAS_DA_FAIXA = 3
PORTUGUES = frozenset({
    "não", "nao", "que", "uma", "para", "com", "dos", "das", "você", "voce", "isso", "esse", "essa", "está", "esta", "são",
    "mas", "por", "mais", "também", "então", "entao", "mapa", "quadro", "cena", "tela", "aqui", "como", "muito", "tem",
    "pode", "ele", "ela", "seu", "sua", "vamos", "nosso", "nossa", "ao", "na", "nas", "nos", "pelo", "pela",
})
PORTUGUES_MAXIMO = 0.05
ACENTOS_DO_PORTUGUES = "ãõçâêôáéíóúà"
DETERMINANTES = frozenset({"the", "a", "an", "my", "your", "our", "this", "that", "these", "those", "his", "her", "their", "its", "every", "each"})
ANTES_DE_SUBSTANTIVO = DETERMINANTES | {"of", "what", "which", "any", "some", "one", "another", "same", "kind", "sort"}
REDUCOES = (
    ("want to", "wanna", DETERMINANTES), ("going to", "gonna", DETERMINANTES), ("got to", "gotta", DETERMINANTES),
    ("let me", "lemme", frozenset()), ("give me", "gimme", frozenset()), ("i don't know", "dunno", frozenset()),
    ("kind of", "kinda", frozenset()), ("sort of", "sorta", frozenset()), ("out of", "outta", frozenset({"memory", "range", "scope", "bounds", "sync", "date", "order"})),
    ("lot of", "lotta", frozenset()), ("lots of", "lotta", frozenset()),
)
ESCRITA_PALAVRAS_POR_FRASE = 25
ESCRITA_ORACOES_ENCAIXADAS = 3
ESCRITA_NIVEL_DE_LEITURA = {"en": 8, "pt": 9}
ESCRITA_SILABAS_DA_PALAVRA_LONGA = {"en": 4, "pt": 5}
ESCRITA_LEITURA_A_PARTIR_DE = 100
ESCRITA_REPETIDA_PALAVRAS = 4
ESCRITA_REPETIDA_PARTE = 0.75
ESCRITA_REPETIDA_PARTE_DA_ANTIGA = 0.5
ESCRITA_RELEMBRAR_ATE = 6
ESCRITA_FRAGMENTO_ATE = 3
ESCRITA_LINHAS_POR_BLOCO = 2
ESCRITA_LETRAS_POR_PARAGRAFO = 160
ESCRITA_CONVERSA_A_PARTIR_DE = 3
ESCRITA_SEGUIDAS_SEM_VOCE = 12
