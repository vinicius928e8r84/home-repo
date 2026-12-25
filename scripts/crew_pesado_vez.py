from itertools import takewhile

PASSAGENS = 3


def na_frente(ficha, esperando):
    return list(takewhile(lambda x: x["id"] != ficha["id"], esperando))


def segura(ficha, rodando, maximo):
    cabe = rodando < ficha.get("limite", maximo)
    return cabe or ficha.get("ultrapassada", 0) >= PASSAGENS


def ultrapassar(frente, gravar):
    for ficha in frente:
        gravar({**ficha, "ultrapassada": ficha.get("ultrapassada", 0) + 1})
