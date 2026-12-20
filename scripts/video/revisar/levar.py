import re
from pathlib import Path

from scripts.video.revisar.entrada import ErroDeRevisao

LINHA = re.compile(r"^\|\s*\d+\s*\|[^|]*\|\s*`([^`]+)`\s*\|\s*([\d:.]+)\s*–\s*([\d:.]+)\s*\|\s*([\d:.]+)\s*\|")
FOLGA_S = 0.05


def segundos(marca):
    minutos, resto = marca.split(":")
    return int(minutos) * 60 + float(resto)


def lista_de(video, duracao):
    arquivo = Path(video).with_name(Path(video).stem + "-lista-de-cortes.md")
    if not arquivo.is_file():
        raise ErroDeRevisao(f"falta {arquivo.name} ao lado do vídeo: sem a lista de cortes não sei onde cada nota cai na outra versão (python -m scripts.video montar <parte.json> lista)")
    achados = [LINHA.match(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines()]
    trechos = [(f, segundos(a), segundos(b), segundos(e)) for f, a, b, e in (m.groups() for m in achados if m)]
    if not trechos:
        raise ErroDeRevisao(f"{arquivo.name} não tem nenhuma linha de trecho")
    fins = [t[3] for t in trechos[1:]] + [duracao]
    return [{"fonte": f, "de": a, "ate": b, "entra": e, "vel": (b - a) / (fim - e)} for (f, a, b, e), fim in zip(trechos, fins) if fim > e]


def na_fonte(t, lista):
    for c in lista:
        if c["entra"] <= t <= c["entra"] + (c["ate"] - c["de"]) / c["vel"]:
            return c["fonte"], c["de"] + (t - c["entra"]) * c["vel"]
    return None


def na_nova(fonte, s, lista):
    for c in lista:
        if c["fonte"] == fonte and c["de"] - FOLGA_S <= s <= c["ate"] + FOLGA_S:
            return round(c["entra"] + (min(max(s, c["de"]), c["ate"]) - c["de"]) / c["vel"], 3)
    return None


def levar_tempo(t, antes, nova):
    origem = na_fonte(t, antes)
    return None if origem is None else na_nova(*origem, nova)


def mover(nota, antes, nova, de):
    t = levar_tempo(nota["t"], antes, nova)
    if t is None:
        return None
    fim = None if nota["end"] is None else levar_tempo(nota["end"], antes, nova)
    palavras = None
    if nota["words"]:
        pontas = [levar_tempo(nota["words"][c], antes, nova) for c in ("start", "end")]
        palavras = None if None in pontas else {**nota["words"], "start": pontas[0], "end": pontas[1]}
    return {**nota, "t": t, "end": fim if fim is not None and fim >= t else None, "words": palavras, "antes": nota["t"], "de": de, "video": "new"}


def levar(notas, antes, nova, de):
    colocadas, sem_lugar = [], []
    for nota in notas:
        movida = {**nota, "de": de} if nota["t"] is None else mover(nota, antes, nova, de)
        if movida:
            colocadas.append(movida)
        else:
            sem_lugar.append({**nota, "de": de})
    return colocadas, sem_lugar
