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
