import numpy as np

from scripts.video.conferir import cache
from scripts.video.montar.base import FF, rodar

LARGURA, ALTURA = 48, 27
LOTE = 6


def _decodificar(video, fps, i):
    r = rodar(FF + ["-threads", "2", "-ss", f"{i / fps:.3f}", "-i", str(video), "-frames:v", str(LOTE), "-vf", f"fps={fps},scale={LARGURA}:{ALTURA},format=gray", "-f", "rawvideo", "-"], capture_output=True)
    quadros = np.frombuffer(r.stdout, dtype=np.uint8).reshape(-1, ALTURA, LARGURA) if r.stdout else np.zeros((0, ALTURA, LARGURA), dtype=np.uint8)
    return quadros


def _arquivo_do_lote(video, fps, i):
    dados = [cache.identidade_do_arquivo(video), fps, i, LOTE, LARGURA, ALTURA, cache.versao_do_ffmpeg()]
    return cache.caminho(cache.pasta_padrao(), "rosto", cache.chave(("rosto",), dados), "npz")


def _lido(destino):
    try:
        with np.load(destino, allow_pickle=False) as z:
            quadros = z["q"]
        return quadros if quadros.dtype == np.uint8 and quadros.shape[1:] == (ALTURA, LARGURA) else None
    except (OSError, ValueError, KeyError, EOFError):
        return None


def _lote(video, fps, i):
    try:
        destino = _arquivo_do_lote(video, fps, i)
    except OSError:
        destino = None
    quadros = _lido(destino) if destino is not None and destino.is_file() else None
    if quadros is None:
        quadros = _decodificar(video, fps, i)
        if destino is not None and len(quadros):
            try:
                cache.gravar_atomico(destino, lambda tmp: cache.salvar_npz(tmp, {"q": quadros}))
            except OSError:
                pass
    return {i + k: q.astype(np.int16) for k, q in enumerate(quadros)}


def salto_de(P, f):
    video = getattr(f, "video", None)
    if not P.pd.ritmo.rosto_parado or video is None or not video.exists():
        return None
    fps, guardados = P.pd.quadro.fps, {}

    def quadro(i):
        if i not in guardados:
            guardados.update(_lote(video, fps, i))
        return guardados.get(i)

    def salto(a, b):
        qa, qb = quadro(int(a * fps)), quadro(int(b * fps))
        return 0.0 if qa is None or qb is None else float(np.abs(qa - qb).mean())
    return salto
