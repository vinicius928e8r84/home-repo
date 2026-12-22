import hashlib
import shutil
from pathlib import Path

from scripts.video.montar.base import ErroDeMontagem, rodar
from scripts.video.montar.imagem import quantos_quadros


def config(P, cena):
    return getattr(P, "cenas", {}).get(cena, {}).get("camada")


def _entradas(c, n):
    arq = Path(c["render"]).parent / "entradas" / f"cena-{n:02d}.json"
    if not arq.exists():
        raise ErroDeMontagem(f"camada do mapa: nao achei as entradas {arq}")
    return arq


def _chave(c, n, quadros, falas):
    pasta = Path(c["render"]).parent
    arquivos = sorted(pasta.glob("*.py")) + sorted(pasta.glob("*.ttf")) + sorted(pasta.glob("roteiro*.json"))
    codigo = b"".join(f.read_bytes() for f in arquivos)
    corpo = codigo + _entradas(c, n).read_bytes() + "\n".join(falas).encode() + f"|{quadros[1] - quadros[0]}".encode()
    return hashlib.sha1(corpo).hexdigest()[:16]


def _ligar(origem, destino):
    for f in origem.iterdir():
        if not f.name.startswith(("cena-", ".")):
            (destino / f.name).symlink_to(f)


CODIGO_DAS_ENTRADAS = "import json, sys, timing; print(json.dumps(timing.cues(int(sys.argv[1]), sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), 0), sort_keys=True))"


def _gravar_entradas(c, cmd, tmp, arq):
    r = rodar([c["python"], "-c", CODIGO_DAS_ENTRADAS] + cmd[2:], cwd=str(tmp), capture_output=True, text=True)
    if r.returncode:
        raise ErroDeMontagem(f"camada do mapa: nao li as horas das entradas ({r.stderr.strip()[-200:]})")
    arq.write_text(r.stdout, encoding="utf-8")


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
    _gravar_entradas(c, cmd, tmp, destino.with_suffix(".entradas.json"))
    (tmp / f"cena-{n:02d}.mp4").replace(destino)
    shutil.rmtree(tmp)


def caminho_da_cena(P, cena, quadros, falas):
    c = config(P, cena)
    if not c:
        return None
    n = c.get("cena", cena)
    c = {**c, "cena": n}
    return P.trab / "camadas" / f"cena-{n:02d}-{_chave(c, n, quadros, falas)}.mp4"


def da_cena(P, cena, quadros, falas):
    destino = caminho_da_cena(P, cena, quadros, falas)
    if destino and not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        c = config(P, cena)
        _render(P, {**c, "cena": c.get("cena", cena)}, quadros, destino)
    return destino


def filtro(tempo, fps, de):
    return (f"[0:v]{tempo},fps={fps}[clipe];[2:v]{tempo},fps={fps},extractplanes=y[masc];[clipe][masc]alphamerge[dono];[1:v]setpts=PTS+{de / fps:.6f}/TB[mapa];"
            "[mapa][dono]overlay=eof_action=pass,format=yuv420p")
