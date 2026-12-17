import hashlib
import json

from scripts.video.montar.base import FF, par, sem_perda
from scripts.video.montar.geo import destino, geo_do, pintar_de
from scripts.video.montar.motion_video import chave_do_motion
from scripts.video.montar.revelacao import revelacoes

PADRAO_DE_GEO = {"fundo": 12, "dono": None, "perfil": [], "zoom_ok": False, "dx": 0, "dy": 0, "nota": None}


def cinza(g):
    return f"0x{g:02X}{g:02X}{g:02X}"


def _pedacos(c, faixas):
    x0, y0, x1, y1 = c
    out, y = [], y0
    for fy0, fy1, xa, xb in sorted(faixas):
        if fy0 > y:
            out.append([x0, y, x1, fy0])
        a, b = max(y, fy0), min(y1, fy1)
        if xa - 6 > x0:
            out.append([x0, a, xa - 6, b])
        if xb + 6 < x1:
            out.append([xb + 6, a, x1, b])
        y = b
    if y < y1:
        out.append([x0, y, x1, y1])
    return out


def _juntar(pedacos):
    juntas = []
    for r in pedacos:
        ant = next((j for j in juntas if j[0] == r[0] and j[2] == r[2] and j[3] == r[1]), None)
        if ant:
            ant[3] = r[3]
        else:
            juntas.append(list(r))
    return juntas


def cortar_caixa(c, perfil):
    x0, y0, x1, y1 = c
    faixas = [f for f in perfil if f[0] < y1 and f[1] > y0 and f[2] < x1 and f[3] > x0]
    if not faixas:
        return [c]
    return _juntar(_pedacos(c, faixas))


def _filtro_de_camera(P, tela, z):
    if z == 1.0 or tela.get("zoom") == "nenhum":
        return "null"
    q = P.pd.quadro
    ax, ay = tela.get("ancora", P.pd.zoom.ancora)
    w, h = par(q.largura * z), par(q.altura * z)
    return f"scale={w}:{h}:flags=lanczos,crop={q.largura}:{q.altura}:{par((w - q.largura) * ax)}:{par((h - q.altura) * ay)}"


def _passos_do_elemento(e, base, tempos):
    t0, dur, passos, duracao = tempos
    if t0 >= dur:
        return [f"{base}{e['alfa']:.3f}:t=fill"]
    cad = [f"{base}{e['alfa']:.3f}:t=fill:enable='lt(t,{t0:.4f})'"] if t0 > 0 else []
    for i in range(passos):
        a, b = t0 + i * duracao / passos, t0 + (i + 1) * duracao / passos
        if b <= 0 or a >= dur:
            continue
        alfa = e["alfa"] * (1 - (i + 1) / (passos + 1))
        cad.append(f"{base}{alfa:.3f}:t=fill:enable='gte(t,{a:.4f})*lt(t,{b:.4f})'")
    return cad


def _caixa_deslocada(P, e, g):
    q = P.pd.quadro
    x0, y0, x1, y1 = e["caixa"]
    return [max(0, x0 + g["dx"]), max(0, y0 + g["dy"]), min(q.largura, x1 + g["dx"]), min(q.altura, y1 + g["dy"])]


def _da_revelacao(P, p, contexto):
    g, perfil, cor, rev = contexto
    rv, fps = P.pd.revelacao, P.pd.quadro.fps
    passos = max(2, int(round(rv.duracao * fps / 2)))
    dur, cad = p["n"] / fps, []
    for e in rev["els"]:
        t0 = e["t"] - p["t"]
        if t0 + rv.duracao <= 0:
            continue
        for x0, y0, x1, y1 in cortar_caixa(_caixa_deslocada(P, e, g), perfil):
            if x1 - x0 >= 2 and y1 - y0 >= 2:
                cad += _passos_do_elemento(e, f"drawbox={x0}:{y0}:{x1 - x0}:{y1 - y0}:{cor}@", (t0, dur, passos, rv.duracao))
    return cad


def _com_o_dono_ampliado(P, d, z, cad_cor):
    cad, cor = cad_cor
    x0, y0, x1, y1 = d
    X0, Y0, X1, Y1 = destino(d, z, P.pd.quadro.largura)
    cad = cad + [f"drawbox={x0}:{y0}:{x1 - x0}:{y1 - y0}:{cor}:t=fill"]
    return (f"split[a][b];[b]crop={x1 - x0}:{y1 - y0}:{x0}:{y0},scale={X1 - X0}:{Y1 - Y0}:flags=lanczos[d];"
            f"[a]{','.join(cad)}[e];[e][d]overlay={X0}:{Y0}")


def _filtro_de_mapa(P, t, p):
    z = p["zoom"]
    g = geo_do(P, t) or PADRAO_DE_GEO
    cor, d = cinza(g["fundo"]), g["dono"]
    perfil = g.get("perfil") or ([[d[1], d[3], d[0], d[2]]] if d else [])
    cad = [f"drawbox={x0}:{y0}:{x1 - x0}:{y1 - y0}:{cor}:t=fill"
           for c in pintar_de(P, P.fontes[t["fonte"]].video) for x0, y0, x1, y1 in cortar_caixa(c, perfil)]
    rev = revelacoes(P).get(p["cena"])
    if rev and g["nota"] is not None and g["nota"] >= P.cfg.get("nota_minima", P.pd.revelacao.nota_minima):
        cad += _da_revelacao(P, p, (g, perfil, cor, rev))
    if d is None or z == 1.0 or not g["zoom_ok"]:
        return ",".join(cad) or "null"
    return _com_o_dono_ampliado(P, d, z, (cad, cor))


def filtro_da(P, p):
    tela = P.telas[p["tela"]]
    if tela.get("zoom") != "dono":
        return _filtro_de_camera(P, tela, p["zoom"])
    return _filtro_de_mapa(P, P.trechos[p["k"]], p)


def _clipe_de_cobertura(P, p):
    z, rv = P.pd.zoom, P.pd.revelacao
    chave = json.dumps([P.coberturas[p["cob"]], p["t"], p["n"], z.cobertura_z0, z.cobertura_avanco, rv.duracao, z.rodape], sort_keys=True)
    return P.clipes_dir / f"cob-{hashlib.sha1(chave.encode()).hexdigest()[:16]}.mp4", None


def _clipe_com_motion(P, p, filtro):
    f, q = P.fontes[p["fonte"]], P.pd.quadro
    chave = f"{f.video}|{p['f0']}|{p['n']}|{filtro}|{chave_do_motion(P, p)}"
    arq = P.clipes_dir / f"mot-{hashlib.sha1(chave.encode()).hexdigest()[:16]}.mp4"
    ss = int(p["f0"] * 1e6 / q.fps) / 1e6
    cmd = FF + ["-y", "-threads", str(P.pd.codificacao.fios), "-ss", f"{ss:.6f}", "-i", str(f.video), "-f", "rawvideo", "-pix_fmt", "rgba",
                "-s", f"{q.largura}x{q.altura}", "-r", str(q.fps), "-i", "-", "-an", "-frames:v", str(p["n"]), "-filter_threads", "1", "-filter_complex",
                f"[0:v]{filtro},fps={q.fps}[b];[b][1:v]overlay=format=auto:eof_action=repeat,format=yuv420p[v]", "-map", "[v]"] + sem_perda(P.pd)
    return arq, cmd


def clipe_de(P, p):
    if p.get("cob") is not None:
        return _clipe_de_cobertura(P, p)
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
    return arq, cmd
