from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

VOZ = "en-US-AndrewNeural"
VELOCIDADE = "+0%"
LENTA = 0.8
TAXA_HZ = 24000
TENTATIVAS = 6
ESPERA_S = 25
UNIDADE_DO_SERVICO_S = 1e7


class ErroDeVoz(Exception):
    pass


def falante_do_edge(nome: str = VOZ):
    def falante(texto: str):
        import edge_tts

        return edge_tts.Communicate(texto, nome, rate=VELOCIDADE, boundary="WordBoundary")

    return falante


async def pedir(texto: str, destino: Path, falante) -> list[dict]:
    marcas = []
    with open(destino, "wb") as arquivo:
        async for pedaco in falante(texto).stream():
            if pedaco["type"] == "audio":
                arquivo.write(pedaco["data"])
            elif pedaco["type"] == "WordBoundary":
                inicio = pedaco["offset"] / UNIDADE_DO_SERVICO_S
                fim = inicio + pedaco["duration"] / UNIDADE_DO_SERVICO_S
                marcas.append({"t": pedaco["text"], "ini": round(inicio, 3), "fim": round(fim, 3)})
    return marcas


async def sintetizar(texto: str, destino: Path, falante, espera_s: float = 2.0) -> list[dict]:
    falha = "sem tentativa"
    for tentativa in range(TENTATIVAS):
        try:
            marcas = await asyncio.wait_for(pedir(texto, destino, falante), ESPERA_S)
            if marcas:
                return marcas
            falha = "o serviço devolveu áudio sem o tempo das palavras"
        except Exception as erro:
            falha = str(erro) or type(erro).__name__
        await asyncio.sleep(espera_s * (tentativa + 1))
    raise ErroDeVoz(f"a voz modelo não saiu depois de {TENTATIVAS} tentativas: {falha}")


def pedido(texto: str, nome: str = VOZ) -> dict:
    return {"texto": texto, "voz": nome, "velocidade": VELOCIDADE}


def em_cache(texto: str, base: Path, nome: str = VOZ) -> list[dict] | None:
    mp3, ficha = base.with_suffix(".mp3"), base.with_suffix(".json")
    if not (mp3.exists() and ficha.exists()):
        return None
    guardado = json.loads(ficha.read_text("utf-8"))
    return guardado["marcas"] if {c: guardado.get(c) for c in pedido(texto)} == pedido(texto, nome) else None


async def garantir(texto: str, base: Path, falante, nome: str = VOZ) -> list[dict]:
    marcas = em_cache(texto, base, nome)
    if marcas is not None:
        return marcas
    if falante is None:
        raise ErroDeVoz(f"a voz {nome} de {base.name} não está guardada e a montagem foi pedida sem rede")
    marcas = await sintetizar(texto, base.with_suffix(".mp3"), falante)
    base.with_suffix(".json").write_text(json.dumps({**pedido(texto, nome), "marcas": marcas}, ensure_ascii=False), "utf-8")
    return marcas


def comando_de_onda(origem: Path, destino: Path, ritmo: float) -> list[str]:
    filtro = [] if ritmo == 1 else ["-filter:a", f"atempo={ritmo}"]
    return [
        "nice", "-n", "19", "ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-threads", "1",
        "-i", str(origem), *filtro, "-ac", "1", "-ar", str(TAXA_HZ), "-c:a", "pcm_s16le", str(destino),
    ]


def onda(origem: Path, destino: Path, ritmo: float = 1.0, rodar=subprocess.run) -> Path:
    if destino.exists() and destino.stat().st_mtime >= origem.stat().st_mtime:
        return destino
    resposta = rodar(comando_de_onda(origem, destino, ritmo), capture_output=True, text=True, check=False)
    if resposta.returncode != 0 or not destino.exists():
        motivo = (resposta.stderr.strip().splitlines() or ["o ffmpeg não gerou o áudio"])[-1]
        raise ErroDeVoz(f"não consegui converter {origem.name}: {motivo}")
    return destino
