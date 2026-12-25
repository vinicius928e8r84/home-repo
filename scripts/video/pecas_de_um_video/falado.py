import html
import json
import os
import re
from pathlib import Path

TEMPO = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})")
MARCA = re.compile(r"</?[a-zA-Z0-9][^>]*>|\{\\[^}]*\}|\[[^\]]*\]|♪|>{2,}")
MODELO_PEQUENO = "small"


class ErroDePecas(Exception):
    pass


def _segundos(h, m, s, ms):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def _repartir(texto, inicio, fim):
    palavras = texto.split()
    pesos = [len(p) + 2 for p in palavras]
    total, passado, saida = sum(pesos), 0, []
    for palavra, peso in zip(palavras, pesos):
        a = inicio + (fim - inicio) * passado / total
        passado += peso
        saida.append({"palavra": palavra, "inicio": round(a, 3), "fim": round(inicio + (fim - inicio) * passado / total, 3)})
    return saida


def _sem_grito(palavras):
    if any(c.islower() for p in palavras for c in p["palavra"]):
        return palavras
    abre = True
    for p in palavras:
        baixa = p["palavra"].lower()
        p["palavra"] = baixa[:1].upper() + baixa[1:] if abre or re.match(r"i(\W|$)", baixa) else baixa
        abre = bool(re.search(r"[.?!]\W*$", baixa))
    return palavras


def de_legenda(texto):
    palavras, anterior = [], []
    for bloco in re.split(r"\n\s*\n", texto.replace("\r\n", "\n")):
        achado = TEMPO.search(bloco)
        if not achado:
            continue
        linhas = [html.unescape(MARCA.sub("", x)).strip() for x in bloco[achado.end():].split("\n")[1:]]
        novas = [x for x in linhas if x and x not in anterior]
        anterior = linhas
        if novas:
            palavras += _repartir(" ".join(novas), _segundos(*achado.groups()[:4]), _segundos(*achado.groups()[4:]))
    return _sem_grito(palavras)


def colar_hifen(palavras):
    saida = []
    for p in palavras:
        if saida and re.match(r"-\w", p["palavra"]):
            saida[-1] = {**saida[-1], "palavra": saida[-1]["palavra"] + p["palavra"], "fim": p["fim"]}
        else:
            saida.append(p)
    return saida


def de_json(dados):
    lista = dados.get("palavras") or [p for s in dados.get("segments", []) for p in s.get("words", [])] if isinstance(dados, dict) else dados
    try:
        return [{
            "palavra": str(p.get("palavra", p.get("word", p.get("w")))).strip(),
            "inicio": float(p.get("inicio", p.get("start", p.get("s")))),
            "fim": float(p.get("fim", p.get("end", p.get("e")))),
        } for p in lista]
    except (AttributeError, TypeError, ValueError) as erro:
        raise ErroDePecas("a transcrição .json precisa de uma lista de palavras com palavra, inicio e fim") from erro


def ler(caminho):
    texto = Path(caminho).read_text(encoding="utf-8-sig")
    palavras = de_json(json.loads(texto)) if str(caminho).endswith(".json") else de_legenda(texto)
    if not palavras:
        raise ErroDePecas(f"{caminho}: não achei nenhuma fala com tempo; use .srt, .vtt ou .json")
    return colar_hifen(sorted(palavras, key=lambda p: p["inicio"]))


def ouvir(video, idioma=None, modelo=MODELO_PEQUENO):
    from scripts.video import audio, transcricao

    try:
        from faster_whisper import WhisperModel
    except ImportError as erro:
        raise ErroDePecas("sem --transcricao eu preciso ouvir o vídeo: pip install -r scripts/video/requirements.txt") from erro
    motor = WhisperModel(modelo, device="cpu", compute_type="int8", cpu_threads=2)
    with audio.pasta_de_trabalho() as pasta:
        wav = audio.extrair(str(video), os.path.join(pasta, "fala.wav"), faixa=0)
        segmentos, _ = motor.transcribe(
            transcricao.ler_wav(wav), language=idioma, word_timestamps=True, beam_size=1, condition_on_previous_text=False, vad_filter=True, vad_parameters=transcricao.VAD,
        )
        return colar_hifen([transcricao.palavra_do_modelo(p, 0.0) for s in segmentos for p in (s.words or [])])
