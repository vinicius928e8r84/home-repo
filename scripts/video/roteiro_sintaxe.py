import functools

MODELO = "en_core_web_sm"


@functools.lru_cache(maxsize=None)
def modelo():
    import spacy

    return spacy.load(MODELO, disable=("ner",))


@functools.lru_cache(maxsize=4096)
def analisar(frase):
    return modelo()(frase)
