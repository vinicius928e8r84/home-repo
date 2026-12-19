import numpy as np

from scripts.video.montar.base import FF, rodar

LARGURA, ALTURA = 48, 27
LOTE = 6


def _lote(video, fps, i):
    r = rodar(FF + ["-threads", "2", "-ss", f"{i / fps:.3f}", "-i", str(video), "-frames:v", str(LOTE), "-vf", f"fps={fps},scale={LARGURA}:{ALTURA},format=gray", "-f", "rawvideo", "-"], capture_output=True)
    quadros = np.frombuffer(r.stdout, dtype=np.uint8).reshape(-1, ALTURA, LARGURA) if r.stdout else np.zeros((0, ALTURA, LARGURA), dtype=np.uint8)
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
