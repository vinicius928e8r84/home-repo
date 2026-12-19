import functools
import importlib.util

MODELO = "en_core_web_sm"


@functools.cache
def modelo():
    import spacy

    return spacy.load(MODELO, disable=("ner",))


@functools.lru_cache(maxsize=4096)
def analisar(frase):
    return modelo()(frase)


def disponivel():
    return importlib.util.find_spec("spacy") is not None and importlib.util.find_spec(MODELO) is not None
