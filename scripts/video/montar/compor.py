import hashlib
import json
import subprocess

import numpy as np
from PIL import Image

from scripts.video.montar import chave_relativa
from scripts.video.montar.base import FF, ErroDeMontagem, com_cano_largo, sem_perda
from scripts.video.montar.dono import Dono, caixa_da_silhueta
from scripts.video.montar.fundo import no_fundo
from scripts.video.montar.geo import geo_do, pintar_de
from scripts.video.montar.imagem import DE_RGB, abrir_rgb, fechar_rgb, ler_rgb
from scripts.video.montar.mapa_pronto import MapaPronto
from scripts.video.montar.motion_video import Pintor, chave_do_motion
from scripts.video.montar.placa import placa, placa_limpa
from scripts.video.montar.revelacao import revelacoes

VERSAO = 3
SO_DO_DONO = ("limiar", "limiar_baixo", "alcance_do_cabelo", "alcance_da_mao", "alcance", "abrir", "area_minima", "engordar", "pena")
SEM_GEO = {"dono": None, "zoom_ok": False, "dx": 0, "dy": 0, "nota": None}


def e_de_mapa(P, p):
    return p.get("cob") is None and P.telas[p["tela"]].get("zoom") == "dono"


def _geo(P, t):
    return geo_do(P, t) or SEM_GEO


def _mapa_da_cena(P, p):
    t, mapa = P.trechos[p["k"]], P.cenas[p["cena"]].get("mapa")
    if not mapa or t.get("sem_mapa_pronto"):
        return None
    return dict(mapa, ancoras=t["ancoras_do_mapa"]) if t.get("ancoras_do_mapa") else mapa


def _com_camada(P, p):
    return bool(P.cenas[p["cena"]].get("camada"))


def _revelados(P, p, g):
    if _com_camada(P, p):
        return []
    rev = revelacoes(P).get(p["cena"])
    if not rev or _mapa_da_cena(P, p) or g["nota"] is None or g["nota"] < P.cfg.get("nota_minima", P.pd.revelacao.nota_minima):
        return []
    return [dict(e, caixa=[e["caixa"][0] + g["dx"], e["caixa"][1] + g["dy"], e["caixa"][2] + g["dx"], e["caixa"][3] + g["dy"]]) for e in rev["els"]]


def desenha_do_mapa(P, p):
    sem = [] if _geo(P, P.trechos[p["k"]])["dono"] else ["dono"]
    sem += ["revelacao"] if _mapa_da_cena(P, p) or _com_camada(P, p) else ["mapa_pronto"]
    return ("compor", *sem, *([] if p.get("mot") else ["motion_video"]))


def _campos_do_mapa(P, g):
    campos = {c: v for c, v in vars(P.pd.mapa).items() if c not in ("silhueta_mao", "silhueta_margem") or v}
    for c in () if g["dono"] else SO_DO_DONO:
        campos.pop(c, None)
    return campos


def chave_do_mapa(P, p):
    t, f = P.trechos[p["k"]], P.fontes[p["fonte"]]
    g, pronto = _geo(P, t), _mapa_da_cena(P, p)
    arq = P.rel(pronto["arquivo"]) if pronto else None
    visto = [arq.stat().st_size, int(arq.stat().st_mtime)] if arq and arq.exists() else None
    motion = chave_do_motion(P, p) if p.get("mot") else None
    return json.dumps([VERSAO, str(f.video), p["f0"], p["n"], p["zoom"], t["inicio"], t["fim"], g, pintar_de(P, f.video), chave_relativa.elementos(_revelados(P, p, g), p["t"]),
                       P.pd.revelacao.duracao, pronto, visto, motion, _campos_do_mapa(P, g), *(["camada"] if _com_camada(P, p) else [])], sort_keys=True, default=vars)


def clipe_de_mapa(P, p):
    return P.clipes_dir / f"mapa-{hashlib.sha1(chave_do_mapa(P, p).encode()).hexdigest()[:16]}.mp4"


def sem_aviso(quadro, fundo, avisos):
    for x0, y0, x1, y1 in avisos:
        quadro[y0:y1, x0:x1] = fundo
    return quadro


def revelar(limpa, els, estado, fundo):
    out = limpa.copy()
    cor = np.asarray(fundo, dtype=np.float32)
    for e, v in zip(els, estado):
        a = e["alfa"] * (1.0 - v)
        if a <= 0.0:
            continue
        x0, y0, x1, y1 = [max(0, k) for k in e["caixa"]]
        out[y0:y1, x0:x1] = np.rint(out[y0:y1, x0:x1] * (1.0 - a) + cor * a).astype(np.uint8)
    return out


class Base:
    def __init__(self, P, p):
        t, m = P.trechos[p["k"]], P.pd.mapa
        g, pronto = _geo(P, t), _mapa_da_cena(P, p)
        self.fundo, self.folga, self.dur = list(m.fundo), m.folga_do_fundo, P.pd.revelacao.duracao
        self.avisos = m.sem_aviso
        self.pronto = MapaPronto(P, pronto) if pronto else None
        self.els = _revelados(P, p, g)
        self.limpa = placa_limpa(P, t).copy()
        if g["dono"]:
            x0, y0, x1, y1 = g["dono"]
            self.limpa[y0:y1, x0:x1] = self.fundo
        if _com_camada(P, p):
            self.limpa[:] = self.fundo
        self.estado, self.atual = None, None

    def quadro(self, t, s):
        if self.pronto:
            return sem_aviso(no_fundo(self.pronto.quadro(s), self.fundo, self.folga), self.fundo, self.avisos)
        estado = tuple(round(min(1.0, max(0.0, (t - e["t"]) / self.dur)), 3) for e in self.els)
        if estado != self.estado:
            self.estado, self.atual = estado, revelar(self.limpa, self.els, estado, self.fundo)
        return self.atual

    def fechar(self):
        if self.pronto:
            self.pronto.fechar()


def _por_pil(arr, camada):
    im = Image.fromarray(arr)
    im.paste(camada, (0, 0), camada)
    return np.array(im)


def _colar_dono(arr, recorte, masc, onde):
    util = masc.getbbox()
    if util is None:
        return
    x, y = onde[0] + util[0], onde[1] + util[1]
    h, w = arr.shape[:2]
    mh, mw = util[3] - util[1], util[2] - util[0]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x + mw), min(h, y + mh)
    if x1 <= x0 or y1 <= y0:
        return
    a = np.asarray(masc)[util[1] + y0 - y:util[1] + y1 - y, util[0] + x0 - x:util[0] + x1 - x, None].astype(np.uint16)
    fonte = np.asarray(recorte)[util[1] + y0 - y:util[1] + y1 - y, util[0] + x0 - x:util[0] + x1 - x].astype(np.uint16)
    roi = arr[y0:y1, x0:x1]
    tmp = roi * (255 - a) + fonte * a + 128
    roi[:] = (tmp + (tmp >> 8)) >> 8


def compor(base, camadas, dono):
    baixo, cima = camadas
    arr = base.copy()
    if baixo is not None:
        arr = _por_pil(arr, baixo)
    if dono is not None:
        _colar_dono(arr, *dono)
    if cima is not None:
        arr = _por_pil(arr, cima)
    return arr


def _codificador(P, destino_arq):
    q = P.pd.quadro
    entrada = ["-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{q.largura}x{q.altura}", "-r", str(q.fps), "-i", "-", "-an", "-vf", DE_RGB]
    return com_cano_largo(subprocess.Popen(FF + entrada + sem_perda(P.pd) + [str(destino_arq)], stdin=subprocess.PIPE))


def _codificador_da_mascara(P, destino_arq):
    q = P.pd.quadro
    entrada = ["-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{q.largura}x{q.altura}", "-r", str(q.fps), "-i", "-", "-an"]
    return subprocess.Popen(FF + entrada + ["-c:v", "libx264", "-qp", "0", "-preset", "veryfast", "-pix_fmt", "gray", "-g", "30", str(destino_arq)], stdin=subprocess.PIPE)


def mascara_do_clipe(arq):
    return arq.with_suffix(".masc.mp4")


def _dono_e_mascara(P, dono, quadro, com_mascara):
    if not com_mascara:
        return (dono.camada(quadro) if dono else None), None
    q = P.pd.quadro
    mascara = Image.new("L", (q.largura, q.altura), 0)
    if dono:
        recorte, masc, onde = dono.camada(quadro)
        mascara.paste(masc, onde)
        return (recorte, Image.new("L", recorte.size, 255), onde), mascara.tobytes()
    return None, mascara.tobytes()


def _quadros(P, p, pecas):
    base, dono, pintor, entrada = pecas
    fps = P.pd.quadro.fps
    for i in range(p["n"]):
        quadro = ler_rgb(entrada, P.pd)
        if quadro is None:
            return
        t = p["t"] + i / fps
        camadas = pintor.camadas(t) if pintor else (None, None)
        sobre, mascara = _dono_e_mascara(P, dono, quadro, _com_camada(P, p))
        yield compor(base.quadro(t, (p["f0"] + i) / fps), camadas, sobre).tobytes(), mascara


def base_e_dono(P, p):
    t = P.trechos[p["k"]]
    g, base = _geo(P, t), Base(P, p)
    com_mapa = bool(_mapa_da_cena(P, p))
    caixa = caixa_da_silhueta(g["dono"], P.pd.mapa, P.pd.quadro.largura) if g["dono"] and com_mapa and P.pd.mapa.silhueta else g["dono"]
    apagar = ((), P.pd.mapa.sem_aviso) if base.pronto else ((), ())
    dono = Dono(P.pd, (placa(P, t), caixa), p["zoom"] if g["zoom_ok"] else 1.0, apagar).sobre_mapa(com_mapa, g["dono"]) if g["dono"] else None
    return base, dono


def gravar_mapa(P, p, destino_arq):
    if p.get("mot") and _com_camada(P, p):
        raise ErroDeMontagem(f"cena {p['cena']}: motion em cena com camada do Astra nao entra na composicao final; tire o motion ou a camada")
    f, fps = P.fontes[p["fonte"]], P.pd.quadro.fps
    (base, dono), pintor = base_e_dono(P, p), Pintor(P, p) if p.get("mot") else None
    entrada = abrir_rgb(P.pd, f.video, int(p["f0"] * 1e6 / fps) / 1e6, p["n"])
    saida = _codificador(P, destino_arq)
    masc = _codificador_da_mascara(P, mascara_do_clipe(p["arq"])) if _com_camada(P, p) else None
    try:
        for dados, mascara in _quadros(P, p, (base, dono, pintor, entrada)):
            saida.stdin.write(dados)
            if masc:
                masc.stdin.write(mascara)
    except BrokenPipeError:
        pass
    finally:
        saida.stdin.close()
        if masc:
            masc.stdin.close()
        fechar_rgb(entrada)
        base.fechar()
        if pintor:
            pintor.fechar()
    return saida.wait() == 0 and (masc is None or masc.wait() == 0)
