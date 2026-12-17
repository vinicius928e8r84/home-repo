import asyncio
import json
import os

from scripts.video.ensaio import config

TENTATIVAS = 6
ESPERA_S = 3
UNIDADE = 1e7


class ErroDeSintese(Exception):
    pass


async def uma_vez(texto, ajuste):
    import edge_tts

    comunicacao = edge_tts.Communicate(texto, config.LIMIARES["voz"], boundary="WordBoundary", **ajuste)
    audio, marcas = bytearray(), []
    async for pedaco in comunicacao.stream():
        if pedaco["type"] == "audio":
            audio += pedaco["data"]
        elif pedaco["type"] == "WordBoundary":
            marcas.append((pedaco["text"], pedaco["offset"] / UNIDADE, (pedaco["offset"] + pedaco["duration"]) / UNIDADE))
    return bytes(audio), marcas


async def com_tentativas(texto, ajuste):
    ultimo = None
    for _ in range(TENTATIVAS):
        try:
            return await uma_vez(texto, ajuste)
        except Exception as erro:
            ultimo = erro
            await asyncio.sleep(ESPERA_S)
    raise ErroDeSintese(f"o edge-tts não respondeu depois de {TENTATIVAS} tentativas: {ultimo}")


def sintetizar(texto, jeito, destino):
    ajuste = config.LIMIARES["jeitos"][jeito]
    audio, marcas = asyncio.run(com_tentativas(texto, ajuste))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "wb") as arquivo:
        arquivo.write(audio)
    with open(destino + ".marcas.json", "w", encoding="utf-8") as arquivo:
        json.dump(marcas, arquivo)
    return marcas


