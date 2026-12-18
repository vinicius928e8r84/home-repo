import hashlib
import json
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from scripts.video.conferir import cache
from scripts.video.conferir.base import sondar

ESPERA_S = 0.05
PARADO_S = 300
LOTE = 32
VARIAVEL = "CONFERIR_DECODIFICAR_UMA_VEZ"
SOBRA = 1.2


def ligada():
    return os.environ.get(VARIAVEL, "") not in ("", "0")


@dataclass(frozen=True)
class Fluxo:
    direto: object
    video: str
    taxa: float
    pasta: str
    largura: int
    altura: int

    @property
    def tamanho(self):
        return self.largura * self.altura

    def chave(self):
        texto = json.dumps([cache.identidade_do_arquivo(self.video), self.taxa, [self.largura, self.altura], cache.versao_do_ffmpeg()], sort_keys=True)
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:20]

    def caminhos(self):
        base = Path(self.pasta) / f"cinza-{self.chave()}"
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


def espaco_basta(fluxo):
    try:
        quadros = float(sondar(fluxo.video)["format"]["duration"]) * fluxo.taxa
        return shutil.disk_usage(fluxo.pasta).free > quadros * fluxo.tamanho * SOBRA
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


def escrever_e_repartir(fluxo):
    final, parcial, trava = fluxo.caminhos()
    Path(fluxo.pasta).mkdir(parents=True, exist_ok=True)
    if not espaco_basta(fluxo) or not tomar_a_vez(trava):
        return None
    limpar_outros(fluxo.pasta, final)
    return escritor(fluxo.direto(fluxo.video, fluxo.taxa, 0.0), final, parcial, trava)


def soltar_da_memoria(arquivo, gravado=False):
    if gravado:
        arquivo.flush()
        os.fsync(arquivo.fileno())
    os.posix_fadvise(arquivo.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def gravar(fluxo, arquivo):
    for k, quadro in fluxo:
        arquivo.write(quadro.tobytes())
        arquivo.flush()
        if k % LOTE == LOTE - 1:
            soltar_da_memoria(arquivo, True)
        yield k, quadro


def escritor(fluxo, final, parcial, trava):
    completo = False
    try:
        with open(parcial, "wb") as arquivo:
            yield from gravar(fluxo, arquivo)
        completo = True
    finally:
        if completo:
            os.replace(parcial, final)
        else:
            Path(parcial).unlink(missing_ok=True)
        Path(trava).unlink(missing_ok=True)


def abrir(final, parcial):
    for caminho in (final, parcial):
        try:
            return open(caminho, "rb")
        except FileNotFoundError:
            continue
    return None


def seguir(fluxo, inicio):
    final, parcial, trava = fluxo.caminhos()
    arquivo = abrir(final, parcial if inicio <= 0 else final)
    if arquivo is None:
        return None
    return lendo(fluxo, arquivo, round(inicio * fluxo.taxa))


def terminou(arquivo, k, tamanho, final):
    if not final.exists():
        return None
    arquivo.seek(k * tamanho)
    return not arquivo.read(tamanho)


def depois_do_curto(fluxo, arquivo, k, visto):
    final, _, trava = fluxo.caminhos()
    arquivo.seek(k * fluxo.tamanho)
    fim = terminou(arquivo, k, fluxo.tamanho, final)
    if fim:
        return "fim"
    if fim is None and escritor_vivo(trava) and time.monotonic() - visto < PARADO_S:
        time.sleep(ESPERA_S)
    elif fim is None and not final.exists():
        return "direto"
    return "seguir"


def quadro_lido(arquivo, k, dados, forma):
    if k % LOTE == LOTE - 1:
        soltar_da_memoria(arquivo)
    return np.frombuffer(dados, np.uint8).reshape(forma)


def lendo(fluxo, arquivo, k):
    forma = (fluxo.altura, fluxo.largura)
    arquivo.seek(k * fluxo.tamanho)
    visto = time.monotonic()
    with arquivo:
        while True:
            dados = arquivo.read(fluxo.tamanho)
            if len(dados) == fluxo.tamanho:
                visto = time.monotonic()
                yield k, quadro_lido(arquivo, k, dados, forma)
                k += 1
                continue
            rumo = depois_do_curto(fluxo, arquivo, k, visto)
            if rumo != "seguir":
                break
    if rumo == "direto":
        yield from ((k + j, q) for j, q in fluxo.direto(fluxo.video, fluxo.taxa, k / fluxo.taxa))
