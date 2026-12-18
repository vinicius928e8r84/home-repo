import hashlib
import json
import os
import shutil
import time
from pathlib import Path

import numpy as np

from scripts.video.conferir import cache
from scripts.video.conferir.base import sondar

ESPERA_S = 0.05
PARADO_S = 300
LOTE = 32
VARIAVEL = "CONFERIR_DECODIFICAR_UMA_VEZ"


def ligada():
    return os.environ.get(VARIAVEL, "") not in ("", "0")
SOBRA = 1.2


def chave(video, taxa, forma):
    texto = json.dumps([cache.identidade_do_arquivo(video), taxa, forma, cache.versao_do_ffmpeg()], sort_keys=True)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:20]


def caminhos(pasta, video, taxa, forma):
    base = Path(pasta) / f"cinza-{chave(video, taxa, forma)}"
    return base.with_suffix(".gray"), base.with_suffix(".parcial"), base.with_suffix(".trava")


def vivo(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def escritor_vivo(trava):
    try:
        return vivo(int(Path(trava).read_text()))
    except (OSError, ValueError):
        return False


def espaco_basta(pasta, video, taxa, tamanho):
    try:
        quadros = float(sondar(video)["format"]["duration"]) * taxa
        return shutil.disk_usage(pasta).free > quadros * tamanho * SOBRA
    except (OSError, KeyError, ValueError, TypeError):
        return False


def limpar_outros(pasta, final):
    for velho in Path(pasta).glob("cinza-*"):
        if velho.stem != final.stem and not (velho.with_suffix(".trava")).exists():
            velho.unlink(missing_ok=True)


def tomar_a_vez(trava):
    try:
        fd = os.open(trava, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        if escritor_vivo(trava):
            return False
        Path(trava).unlink(missing_ok=True)
        return tomar_a_vez(trava)
    with os.fdopen(fd, "w") as arquivo:
        arquivo.write(str(os.getpid()))
    return True


def escrever_e_repartir(direto, video, taxa, pasta, forma, tamanho):
    final, parcial, trava = caminhos(pasta, video, taxa, forma)
    Path(pasta).mkdir(parents=True, exist_ok=True)
    if not espaco_basta(pasta, video, taxa, tamanho) or not tomar_a_vez(trava):
        return None
    limpar_outros(pasta, final)
    return escritor(direto(video, taxa, 0.0), final, parcial, trava)


def soltar_da_memoria(arquivo, gravado=False):
    if gravado:
        arquivo.flush()
        os.fsync(arquivo.fileno())
    os.posix_fadvise(arquivo.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def escritor(fluxo, final, parcial, trava):
    completo = False
    try:
        with open(parcial, "wb") as arquivo:
            for k, quadro in fluxo:
                arquivo.write(quadro.tobytes())
                arquivo.flush()
                if k % LOTE == LOTE - 1:
                    soltar_da_memoria(arquivo, True)
                yield k, quadro
        completo = True
    finally:
        if completo:
            os.replace(parcial, final)
        else:
            Path(parcial).unlink(missing_ok=True)
        Path(trava).unlink(missing_ok=True)


def seguir(direto, video, taxa, inicio, pasta, forma, largura, altura):
    final, parcial, trava = caminhos(pasta, video, taxa, forma)
    tamanho, k = largura * altura, round(inicio * taxa)
    arquivo = abrir(final, parcial if inicio <= 0 else final)
    if arquivo is None:
        return None
    return lendo(arquivo, final, trava, k, tamanho, (altura, largura), direto, video, taxa)


def abrir(final, parcial):
    for caminho in (final, parcial):
        try:
            return open(caminho, "rb")
        except FileNotFoundError:
            continue
    return None


def lendo(arquivo, final, trava, k, tamanho, forma, direto, video, taxa):
    arquivo.seek(k * tamanho)
    visto = time.monotonic()
    with arquivo:
        while True:
            dados = arquivo.read(tamanho)
            if len(dados) == tamanho:
                visto = time.monotonic()
                if k % LOTE == LOTE - 1:
                    soltar_da_memoria(arquivo)
                yield k, np.frombuffer(dados, np.uint8).reshape(forma)
                k += 1
                continue
            arquivo.seek(k * tamanho)
            if final.exists():
                if arquivo.read(tamanho):
                    arquivo.seek(k * tamanho)
                    continue
                return
            if escritor_vivo(trava) and time.monotonic() - visto < PARADO_S:
                time.sleep(ESPERA_S)
                continue
            if final.exists():
                continue
            yield from ((k + j, q) for j, q in direto(video, taxa, k / taxa))
            return
