import json
import re
import tempfile
from pathlib import Path

from scripts.video.montar.base import FF, rodar
from scripts.video.montar.legenda_largura import FONTES
from scripts.video.pecas_de_um_video.falado import ErroDePecas
from scripts.video.pecas_de_um_video.legenda import ALTURA, AREA_SEGURA, LARGURA

QUADROS_POR_SEGUNDO = 30
SOM_KBPS = 128
TAXA_MAXIMA_KBPS = 4500
TAXA_MINIMA_KBPS = 900
VOLUME_LUFS = -14
SOM_MINIMO_LUFS = -20
QUADROS_NA_FOLHA = 6
LARGURA_NA_FOLHA = 180


def taxa(segundos, teto_mb):
    return int(max(TAXA_MINIMA_KBPS, min(TAXA_MAXIMA_KBPS, teto_mb * 8000 / segundos * 0.94 - SOM_KBPS)))


def _ffmpeg(argumentos, **extra):
    r = rodar([*FF, "-y", *argumentos], capture_output=True, text=True, **extra)
    if r.returncode:
        raise ErroDePecas(f"o ffmpeg falhou: {r.stderr.strip()[-400:]}")
    return r


def gravar(video, destino, corte):
    inicio, fim = corte["janela"]
    caixa, kbps = corte["caixa"], corte["kbps"]
    duracao = fim - inicio
    with tempfile.TemporaryDirectory(prefix="pecas-") as pasta:
        (Path(pasta) / "l.ass").write_text(corte["ass"], encoding="utf-8")
        (Path(pasta) / "fontes").symlink_to(FONTES, target_is_directory=True)
        imagem = (f"fps={QUADROS_POR_SEGUNDO},crop={caixa['w']}:{caixa['h']}:{caixa['x']}:{caixa['y']},"
                  f"scale={LARGURA}:{ALTURA}:flags=bicubic,setsar=1,ass=l.ass:fontsdir=fontes,format=yuv420p")
        som = f"loudnorm=I={VOLUME_LUFS}:TP=-1.5:LRA=11,afade=t=in:d=0.04,afade=t=out:st={duracao - 0.15:.3f}:d=0.15"
        _ffmpeg([
            "-threads", "4", "-ss", f"{inicio:.3f}", "-t", f"{duracao:.3f}", "-i", str(Path(video).resolve()), "-vf", imagem, "-af", som,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", f"{kbps}k", "-bufsize", f"{2 * kbps}k", "-threads", "4",
            "-c:a", "aac", "-b:a", f"{SOM_KBPS}k", "-ar", "48000", "-ac", "2", "-map_metadata", "-1", "-movflags", "+faststart", str(Path(destino).resolve()),
        ], cwd=pasta)


def lugar_da_legenda(ass, duracao):
    with tempfile.TemporaryDirectory(prefix="pecas-") as pasta:
        (Path(pasta) / "l.ass").write_text(ass, encoding="utf-8")
        (Path(pasta) / "fontes").symlink_to(FONTES, target_is_directory=True)
        r = rodar([*[x if x != "error" else "info" for x in FF], "-f", "lavfi", "-i", f"color=black:s={LARGURA}x{ALTURA}:r=2:d={duracao:.2f}",
                   "-vf", "ass=l.ass:fontsdir=fontes,bbox=min_val=40", "-f", "null", "-"], capture_output=True, text=True, cwd=pasta)
    caixas = [tuple(map(int, c)) for c in re.findall(r"x1:(\d+) x2:(\d+) y1:(\d+) y2:(\d+)", r.stderr)]
    if not caixas:
        return None
    return min(c[0] for c in caixas), max(c[1] for c in caixas), min(c[2] for c in caixas), max(c[3] for c in caixas)


def _volume(arquivo):
    r = rodar([*[x if x != "error" else "info" for x in FF], "-i", str(arquivo), "-vn", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    achados = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(achados[-1]) if achados else -70.0


def conferir(arquivo, regras):
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration,size", "-of", "json", str(arquivo)], capture_output=True, text=True)
    dados = json.loads(r.stdout)
    imagem = next(s for s in dados["streams"] if s["codec_type"] == "video")
    medida = {
        "largura": imagem["width"], "altura": imagem["height"], "duracao_s": round(float(dados["format"]["duration"]), 2),
        "mb": round(int(dados["format"]["size"]) / 1e6, 2), "som_lufs": _volume(arquivo),
    }
    achados = []
    if (medida["largura"], medida["altura"]) != (LARGURA, ALTURA):
        achados.append("o tamanho não é 1080x1920")
    if not regras["duracao_minima_s"] <= medida["duracao_s"] <= regras["duracao_maxima_s"]:
        achados.append("a duração saiu do limite")
    if medida["som_lufs"] < SOM_MINIMO_LUFS:
        achados.append("o som está baixo ou mudo")
    return medida, achados


def fora_da_area(caixa):
    if caixa is None:
        return ["a legenda não apareceu"]
    (x1, x2), (y1, y2) = AREA_SEGURA["x"], AREA_SEGURA["y"]
    return [] if caixa[0] >= x1 and caixa[1] <= x2 and caixa[2] >= y1 and caixa[3] <= y2 else [f"a legenda saiu da área segura: {caixa}"]


def folha(cortes, destino):
    entradas, filtros = [], []
    for k, (arquivo, duracao) in enumerate(cortes):
        entradas += ["-i", str(arquivo)]
        filtros.append(f"[{k}:v]fps={QUADROS_NA_FOLHA / duracao:.6f},scale={LARGURA_NA_FOLHA}:-2,tile={QUADROS_NA_FOLHA}x1:padding=4[l{k}]")
    juntas = "".join(f"[l{k}]" for k in range(len(cortes)))
    _ffmpeg([*entradas, "-filter_complex", ";".join(filtros) + f";{juntas}vstack=inputs={len(cortes)}", "-frames:v", "1", "-q:v", "5", str(destino)])
