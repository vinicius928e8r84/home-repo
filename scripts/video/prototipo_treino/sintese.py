import asyncio
import json
import os

from scripts.video.prototipo_treino import config

UNIDADE_DO_SERVICO_S = 1e7


class ErroDeSintese(Exception):
    pass


def falante_do_edge(texto):
    import edge_tts

    return edge_tts.Communicate(texto, config.VOZ, rate=config.VELOCIDADE, boundary="WordBoundary")


async def pedir(texto, destino, falante):
    marcas = []
    with open(destino, "wb") as arquivo:
        async for pedaco in falante(texto).stream():
            if pedaco["type"] == "audio":
                arquivo.write(pedaco["data"])
            elif pedaco["type"] == "WordBoundary":
                inicio = pedaco["offset"] / UNIDADE_DO_SERVICO_S
                marcas.append({"t": pedaco["text"], "ini": round(inicio, 3), "fim": round(inicio + pedaco["duration"] / UNIDADE_DO_SERVICO_S, 3)})
    return marcas


async def sintetizar(texto, destino, falante=falante_do_edge, espera_s=2.0):
    falha = None
    for tentativa in range(config.TENTATIVAS_DE_SINTESE):
        try:
            marcas = await pedir(texto, destino, falante)
            if marcas:
                return marcas
            falha = "o serviço devolveu áudio sem as marcas das palavras"
        except Exception as erro:
            falha = str(erro)
        await asyncio.sleep(espera_s * (tentativa + 1))
    raise ErroDeSintese(f"a voz modelo não saiu depois de {config.TENTATIVAS_DE_SINTESE} tentativas: {falha}")


def pedido(texto):
    return {"texto": texto, "voz": config.VOZ, "velocidade": config.VELOCIDADE}


def em_cache(texto, base):
    if not (os.path.exists(base + ".mp3") and os.path.exists(base + ".json")):
        return None
    with open(base + ".json", encoding="utf-8") as arquivo:
        guardado = json.load(arquivo)
    return guardado["marcas"] if {c: guardado.get(c) for c in pedido(texto)} == pedido(texto) else None


async def garantir(texto, base, falante=falante_do_edge):
    marcas = em_cache(texto, base)
    if marcas is not None:
        return marcas
    marcas = await sintetizar(texto, base + ".mp3", falante)
    with open(base + ".json", "w", encoding="utf-8") as arquivo:
        json.dump({**pedido(texto), "marcas": marcas}, arquivo, ensure_ascii=False)
    return marcas
