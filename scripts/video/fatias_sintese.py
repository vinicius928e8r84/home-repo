import asyncio
import hashlib
import json
import os

PASTA = "voz/fatias"


class ErroDeSintese(Exception):
    pass


def nome_do_cache(texto, voz, velocidade):
    return hashlib.sha1(f"{voz}|{velocidade}|{' '.join(texto.split())}".encode()).hexdigest()[:16]


def _escrever(destino, conteudo):
    with open(destino, "wb") as arquivo:
        arquivo.write(conteudo)


async def _gravar(texto, voz, velocidade, destino):
    import edge_tts

    dados = [p["data"] async for p in edge_tts.Communicate(texto, voz, rate=velocidade).stream() if p["type"] == "audio"]
    _escrever(destino, b"".join(dados))


def sintetizar(texto, pasta, falante, gravar=None):
    voz, velocidade = falante
    gravar = gravar or (lambda t, v, r, d: asyncio.run(_gravar(t, v, r, d)))
    relativo = f"{PASTA}/{nome_do_cache(texto, voz, velocidade)}.mp3"
    destino = os.path.join(pasta, relativo)
    if os.path.isfile(destino) and os.path.isfile(destino + ".json"):
        return relativo
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    try:
        gravar(texto, voz, velocidade, destino)
    except Exception as erro:
        raise ErroDeSintese(f"o edge-tts não gerou o áudio de '{texto}': {erro}") from erro
    if not os.path.isfile(destino) or os.path.getsize(destino) == 0:
        raise ErroDeSintese(f"o edge-tts deixou o áudio de '{texto}' vazio")
    with open(destino + ".json", "w", encoding="utf-8") as arquivo:
        json.dump({"texto": " ".join(texto.split()), "voz": voz, "velocidade": velocidade}, arquivo, ensure_ascii=False)
    return relativo
