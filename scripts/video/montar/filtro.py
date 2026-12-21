import hashlib
import json

from scripts.video.montar import chave_relativa
from scripts.video.montar.base import FF, par, sem_perda
from scripts.video.montar.compor import clipe_de_mapa, desenha_do_mapa, e_de_mapa
from scripts.video.montar.motion_video import chave_do_motion
from scripts.video.montar.selo import com_selo


def _filtro_de_camera(P, tela, z):
    if z == 1.0 or tela.get("zoom") == "nenhum":
        return "null"
    q = P.pd.quadro
    ax, ay = tela.get("ancora", P.pd.zoom.ancora)
    w, h = par(q.largura * z), par(q.altura * z)
    return f"scale={w}:{h}:flags=lanczos,crop={q.largura}:{q.altura}:{par((w - q.largura) * ax)}:{par((h - q.altura) * ay)}"


def filtro_da(P, p):
    return _filtro_de_camera(P, P.telas[p["tela"]], p["zoom"])


def _clipe_de_cobertura(P, p):
    z, rv = P.pd.zoom, P.pd.revelacao
    chave = json.dumps([chave_relativa.janela(P.coberturas[p["cob"]], p["t"]), p["n"], z.cobertura_z0, z.cobertura_avanco, rv.duracao, z.rodape], sort_keys=True)
    if P.coberturas[p["cob"]].get("do_mapa"):
        chave += json.dumps([p["f0"], p["fonte"], P.cenas[p["cena"]]["mapa"]])
    return P.clipes_dir / f"cob-{hashlib.sha1(chave.encode()).hexdigest()[:16]}.mp4", None, "cobertura"


def _clipe_com_motion(P, p, filtro):
    f, q = P.fontes[p["fonte"]], P.pd.quadro
    chave = f"{f.video}|{p['f0']}|{p['n']}|{filtro}|{chave_do_motion(P, p)}"
    arq = P.clipes_dir / f"mot-{hashlib.sha1(chave.encode()).hexdigest()[:16]}.mp4"
    ss = int(p["f0"] * 1e6 / q.fps) / 1e6
    cmd = FF + ["-y", "-threads", str(P.pd.codificacao.fios), "-ss", f"{ss:.6f}", "-i", str(f.video), "-f", "rawvideo", "-pix_fmt", "rgba",
                "-s", f"{q.largura}x{q.altura}", "-r", str(q.fps), "-i", "-", "-an", "-frames:v", str(p["n"]), "-filter_threads", "1", "-filter_complex",
                f"[0:v]{filtro},fps={q.fps}[b];[b][1:v]overlay=format=auto:eof_action=repeat,format=yuv420p[v]", "-map", "[v]"] + sem_perda(P.pd)
    return arq, cmd, "motion_video"


def _clipe_de(P, p):
    if p.get("cob") is not None:
        return _clipe_de_cobertura(P, p)
    if e_de_mapa(P, p):
        return clipe_de_mapa(P, p), None, desenha_do_mapa(P, p)
    f, fps = P.fontes[p["fonte"]], P.pd.quadro.fps
    filtro = filtro_da(P, p)
    if p.get("mot"):
        return _clipe_com_motion(P, p, filtro)
    chave = f"{f.video}|{p['f0']}|{p['n']}|{filtro}"
    arq = P.clipes_dir / f"{f.nome[-19:]}-{p['f0']:06d}-{p['n']:04d}-{hashlib.sha1(chave.encode()).hexdigest()[:10]}.mp4"
    ss = int(p["f0"] * 1e6 / fps) / 1e6
    fios = str(P.pd.codificacao.fios)
    cmd = FF + ["-y", "-threads", fios, "-ss", f"{ss:.6f}", "-i", str(f.video), "-an", "-frames:v", str(p["n"]), "-filter_threads", "1",
                "-filter_complex", f"[0:v]{filtro},fps={fps},format=yuv420p[v]", "-map", "[v]"] + sem_perda(P.pd)
    return arq, cmd, None


def clipe_de(P, p):
    clipe = _clipe_de(P, p)
    return com_selo(P, p, clipe), clipe[1]
