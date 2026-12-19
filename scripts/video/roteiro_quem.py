from scripts.video.roteiro_cenas import frases_de, frases_do_texto
from scripts.video.roteiro_sintaxe import analisar
from scripts.video.roteiro_termos import Achado

VERBOS_DE_QUEM_ASSISTE = frozenset(
    ["run", "see", "watch", "find", "learn", "follow", "look", "notice", "hear", "read", "open", "start", "use", "try", "check", "ask", "tell", "let", "have", "make", "want", "need", "get", "give", "show", "say", "pick", "choose", "point", "name", "review", "approve", "decide", "know", "understand", "remember", "think", "mean", "expect", "imagine", "feel", "take", "keep", "type", "paste", "install", "stop", "set", "send", "call", "send", "meet", "join", "pay", "buy", "click", "press", "hit", "paste", "copy", "save", "name", "set", "love", "like", "hate", "study", "picture", "care", "trust", "leave", "design"]
)
SUJEITOS = frozenset({"you"})


def sujeito_do_verbo(verbo):
    atual = verbo
    while atual is not None:
        for filho in atual.children:
            if filho.dep_ in ("nsubj", "nsubjpass"):
                return filho
        atual = atual.head if atual.dep_ == "conj" and atual.head is not atual else None
    return None


def e_instrucao_ao_agente(verbo):
    return any(f.dep_ in ("xcomp", "ccomp") and f.pos_ == "VERB" and any(n.dep_ == "nsubj" for n in f.children) for f in verbo.children)


def e_hipotese(verbo):
    return verbo.head.lemma_.lower() in ("imagine", "suppose", "pretend") and verbo.dep_ in ("ccomp", "advcl")


def trabalho_do_espectador(doc):
    achados = []
    for verbo in doc:
        if verbo.pos_ != "VERB" or verbo.lemma_.lower() in VERBOS_DE_QUEM_ASSISTE:
            continue
        sujeito = sujeito_do_verbo(verbo)
        if sujeito is None or sujeito.text.lower() not in SUJEITOS or e_instrucao_ao_agente(verbo) or e_hipotese(verbo):
            continue
        if any(f.dep_ == "neg" for f in verbo.children) or any(f.dep_ == "neg" for f in verbo.head.children if verbo.dep_ == "conj"):
            continue
        if any(f.dep_ in ("dobj", "obj") and f.pos_ in ("PRON", "NOUN", "PROPN") for f in verbo.children) or any(f.dep_ == "dobj" for f in verbo.head.children if verbo.dep_ == "conj") or verbo.dep_ == "relcl" and verbo.head.pos_ in ("NOUN", "PROPN", "PRON"):
            achados.append((sujeito.text, verbo.text))
    return achados


def quem_faz(cenas):
    achados = []
    for onde, texto in frases_de(cenas):
        for frase in frases_do_texto(texto):
            if frase.rstrip("\"')").endswith("?"):
                continue
            for sujeito, verbo in trabalho_do_espectador(analisar(frase))[:1]:
                achados.append(Achado(onde, "quem-faz", f"'{sujeito} ... {verbo}': quem assiste só roda e vê; o trabalho (editar, apagar, testar, refatorar) é do agente. Diga 'your agent', 'it' ou 'the agent': {frase}"))
    return achados
