import re

from scripts.video.revisar.entrada import ErroDeRevisao, ler_json

TIPOS = ("folga", "aceleracao", "visual", "gosto")
ACELERA = re.compile(r"acelera|speed (?:it )?up|faster|mais r[áa]pid|slower|mais devagar", re.I)
FOLGA = re.compile(r"cort\w+|\bcut\b|milissegundo|milisegundo|pausa|pause|silence|silêncio|one second|um segundo", re.I)
PERTO_S = 0.5


def tipo_da(nota):
    if nota["kind"] != "fix":
        return "gosto"
    if nota["box"] is None and ACELERA.search(nota["text"]):
        return "aceleracao"
    if nota["box"] is None and FOLGA.search(nota["text"]):
        return "folga"
    return "visual"


def origem_da(nota):
    return f"herdada de {nota['de']}" if nota["de"] else "nova"


def ler(caminho):
    dados = ler_json(caminho)
    lista = dados.get("medidas") if isinstance(dados, dict) else dados
    if not isinstance(lista, list):
        raise ErroDeRevisao(f"{caminho} não é a lista de medidas ({{tipo, t, consertada, medida}})")
    for m in lista:
        if not isinstance(m, dict) or m.get("tipo") not in TIPOS or isinstance(m.get("t"), bool) or not isinstance(m.get("t"), (int, float)) or not isinstance(m.get("medida"), str) or not m["medida"].strip():
            raise ErroDeRevisao(f"{caminho}: medida inválida {m!r} (precisa de tipo em {', '.join(TIPOS)}, t em segundos e medida em texto)")
    return lista


def fechada(nota):
    return bool(nota["medida"]) and nota.get("veredito") != "errado"


def anotar(notas, consertadas=()):
    livres = list(consertadas)
    saida = []
    for nota in notas:
        nova = {**nota, "tipo": tipo_da(nota), "origem": origem_da(nota), "medida": None}
        perto = [m for m in livres if nota["de"] and nota["t"] is not None and m["tipo"] == nova["tipo"] and abs(m["t"] - nota["t"]) <= PERTO_S]
        par = min(perto, key=lambda m: abs(m["t"] - nota["t"]), default=None)
        if par:
            livres.remove(par)
            if par.get("consertada") is True:
                nova["medida"] = par["medida"].strip()
        saida.append(nova)
    return saida
