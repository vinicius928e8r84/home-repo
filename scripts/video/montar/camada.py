import hashlib
import shutil
from pathlib import Path

from scripts.video.montar.base import ErroDeMontagem, rodar
from scripts.video.montar.imagem import quantos_quadros

CHAVE_DO_FUNDO = "0x0c0c0c"


def config(P, cena):
    return P.cenas[cena].get("camada")


def _entradas(c, n):
    arq = Path(c["render"]).parent / "entradas" / f"cena-{n:02d}.json"
    if not arq.exists():
        raise ErroDeMontagem(f"camada do mapa: nao achei as entradas {arq}")
    return arq


def _chave(c, n, quadros, falas):
    pasta = Path(c["render"]).parent
    codigo = b"".join(f.read_bytes() for f in sorted(pasta.glob("*.py")))
    corpo = codigo + _entradas(c, n).read_bytes() + "\n".join(falas).encode() + f"|{quadros[1] - quadros[0]}".encode()
    return hashlib.sha1(corpo).hexdigest()[:16]


def _ligar(origem, destino):
    for f in origem.iterdir():
        if not f.name.startswith(("cena-", ".")):
            (destino / f.name).symlink_to(f)


def _render(P, c, quadros, destino):
    n = c["cena"]
    fps, (de, ate) = P.pd.quadro.fps, quadros
    tmp = destino.with_suffix(".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    _ligar(Path(c["render"]).parent, tmp)
    cmd = [c["python"], "render.py", str(n), str(P.trab / "legendas.ass"), f"{de / fps:.6f}", f"{ate / fps:.6f}"]
    if rodar(cmd, cwd=str(tmp)).returncode or quantos_quadros(tmp / f"cena-{n:02d}.mp4") != ate - de:
        raise ErroDeMontagem(f"camada do mapa: o render da cena {n} falhou ou nao deu {ate - de} quadros")
    (tmp / f"cena-{n:02d}.mp4").replace(destino)
    shutil.rmtree(tmp)


def da_cena(P, cena, quadros, falas):
    c = config(P, cena)
    if not c:
        return None
    n = c.get("cena", cena)
    c = {**c, "cena": n}
    destino = P.trab / "camadas" / f"cena-{n:02d}-{_chave(c, n, quadros, falas)}.mp4"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        _render(P, c, quadros, destino)
    return destino


def filtro(tempo, fps, de):
    return (f"[0:v]{tempo},fps={fps},colorkey={CHAVE_DO_FUNDO}:0.01:0.0[dono];[1:v]setpts=PTS+{de / fps:.6f}/TB[mapa];"
            "[mapa][dono]overlay=eof_action=pass,format=yuv420p")
