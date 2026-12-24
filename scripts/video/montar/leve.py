import copy
import math
import re
import subprocess

import cv2
import numpy as np

from scripts.video.montar import compor, previa
from scripts.video.montar.base import FF, ErroDeMontagem, com_cano_largo, par, rodar
from scripts.video.montar.cobertura import gravar_cobertura
from scripts.video.montar.cursor import achar_cursor
from scripts.video.montar.dono import ABRIR_DA_SILHUETA, BORDA_DA_SILHUETA
from scripts.video.montar.geo import chave_do_trecho, geo
from scripts.video.montar.imagem import fechar_rgb
from scripts.video.montar.mapa_pronto import MapaPronto
from scripts.video.montar.motion_video import gravar_motion
from scripts.video.montar.placa import placa, placa_limpa
from scripts.video.montar.revelacao import revelacoes

FIOS, MEMORIA_MB = 1, previa.MEMORIA_MB
CODIFICAR = ["-c:v", "libx264", "-crf", "12", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "30"]
SEM_CURSOR = 256
TAMANHO = (1920, 1080)
DE_709_PARA_601 = np.array([[0.9136, 0.0785, 0.0079], [-0.105, 1.1722, -0.0671], [0.0096, 0.0322, 0.9582]], dtype=np.float32)
NO_FIM = ",format=yuv420p[v]"
LADOS = ("alcance_do_cabelo", "alcance_da_mao", "abrir", "engordar", "silhueta_fecho", "silhueta_folga_cima", "silhueta_folga_lado", "silhueta_margem")


def vale(P):
    return bool(getattr(P, "clipes_leves", False))


def _lado(P, v):
    return v * previa.LARGURA / P.pd.quadro.largura


def _caixa(P, c):
    return c and [par(_lado(P, v)) for v in c]


def _pequena(img):
    return cv2.resize(img, (previa.LARGURA, previa.ALTURA), interpolation=cv2.INTER_AREA)


def _placa_leve(img):
    return cv2.transform(_pequena(img), DE_709_PARA_601)


def _cor_leve(cor):
    return [int(v) for v in cv2.transform(np.array([[cor]], dtype=np.uint8), DE_709_PARA_601)[0, 0]]


def _abrir(pd, video, desde, quantos=None):
    q, limite = pd.quadro, [] if quantos is None else ["-frames:v", str(quantos)]
    cmd = FF + ["-threads", str(FIOS), "-filter_threads", "1", "-ss", f"{max(0.0, desde):.6f}", "-i", str(video), "-an"] + limite + [
        "-vf", f"fps={q.fps},scale={TAMANHO[0]}:{TAMANHO[1]},format=yuv420p", "-f", "rawvideo", "-"]
    return com_cano_largo(subprocess.Popen(cmd, stdout=subprocess.PIPE))


def _ler_i420(proc):
    w, h = TAMANHO
    dados = proc.stdout.read(w * h * 3 // 2)
    if len(dados) < w * h * 3 // 2:
        return None
    return np.frombuffer(dados, dtype=np.uint8)


def _em_rgb(y):
    w, h = TAMANHO
    lado = (previa.LARGURA, previa.ALTURA)
    planos, a = [], 0
    for larg, alt, para in ((w, h, lado), (w // 2, h // 2, (lado[0] // 2, lado[1] // 2)), (w // 2, h // 2, (lado[0] // 2, lado[1] // 2))):
        planos.append(cv2.resize(y[a:a + larg * alt].reshape(alt, larg), para, interpolation=cv2.INTER_LINEAR).ravel())
        a += larg * alt
    return cv2.cvtColor(np.concatenate(planos).reshape(lado[1] * 3 // 2, lado[0]), cv2.COLOR_YUV2RGB_I420)


def _ler(proc):
    y = _ler_i420(proc)
    return None if y is None else _em_rgb(y)


def _cursores(P, y, regiao):
    w, h = TAMANHO
    rx0, ry0 = int(regiao[0] * w / previa.LARGURA), int(regiao[1] * h / previa.ALTURA)
    recorte = y[:w * h].reshape(h, w)[ry0:, rx0:]
    claro = cv2.convertScaleAbs(recorte, alpha=255 / 219, beta=-16 * 255 / 219)
    caixas = achar_cursor(np.broadcast_to(claro[..., None], (*claro.shape, 3)), P.pd.mapa.cursor)
    m, lado = P.pd.mapa.cursor.margem, previa.LARGURA / w
    return [[int((x0 + rx0 - m) * lado), int((y0 + ry0 - m) * lado), math.ceil((x1 + rx0 + m) * lado), math.ceil((y1 + ry0 + m) * lado)] for x0, y0, x1, y1 in caixas]


def _dono_leve(P, L, dono, y):
    quadro = _em_rgb(y)
    for x0, y0, x1, y1 in _cursores(P, y, dono.r):
        quadro[max(0, y0):y1, max(0, x0):x1] = L.pd.mapa.fundo
    return dono.camada(quadro)


def _escritor(pd, destino):
    entrada = ["-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{previa.LARGURA}x{previa.ALTURA}", "-r", str(pd.quadro.fps), "-i", "-", "-an"]
    cmd = FF + entrada + CODIFICAR + list(pd.codificacao.cor) + ["-threads", str(FIOS), str(destino)]
    return com_cano_largo(subprocess.Popen(cmd, stdin=subprocess.PIPE))


class MapaLeve(MapaPronto):
    def _abrir(self, indice):
        self.fechar()
        self.proc, self.proximo = _abrir(self.pd, self.arq, max(0.0, (indice - 0.25) / self.pd.quadro.fps)), indice

    def _ler(self):
        return _ler(self.proc)


def _padrao_leve(P):
    pd = copy.deepcopy(P.pd)
    m = pd.mapa
    for nome in LADOS:
        setattr(m, nome, max(1, round(_lado(P, getattr(m, nome)))) if getattr(m, nome) else 0)
    m.alcance = [par(_lado(P, v)) for v in m.alcance]
    m.area_minima, m.pena = round(_lado(P, _lado(P, m.area_minima))), _lado(P, m.pena)
    m.silhueta_mao = round(_lado(P, _lado(P, getattr(m, "silhueta_mao", 0))))
    m.sem_aviso = [_caixa(P, c) for c in m.sem_aviso]
    m.cursor.claro = SEM_CURSOR
    m.fundo = _cor_leve(m.fundo)
    m.silhueta_borda, m.silhueta_abrir = round(_lado(P, BORDA_DA_SILHUETA)), max(1, round(_lado(P, ABRIR_DA_SILHUETA)))
    pd.quadro.largura, pd.quadro.altura = previa.LARGURA, previa.ALTURA
    pd.codificacao.sem_perda, pd.codificacao.fios = list(CODIFICAR), FIOS
    return pd


def _geo_leve(P, t):
    g = geo(P, falar=False).get(chave_do_trecho(P, t))
    return g and dict(g, dono=_caixa(P, g["dono"]), dx=round(_lado(P, g["dx"])), dy=round(_lado(P, g["dy"])))


def _revelacoes_leves(P):
    return {c: dict(r, els=[dict(e, caixa=[round(_lado(P, v)) for v in e["caixa"]]) for e in r["els"]]) for c, r in revelacoes(P).items()}


def reduzido(P, p):
    t, L = P.trechos[p["k"]], copy.copy(P)
    L._geo = {chave_do_trecho(P, t): _geo_leve(P, t)}
    L._rev = _revelacoes_leves(P)
    L._placa = (t["i"], _placa_leve(placa(P, t)))
    L._placa_limpa = (t["i"], _placa_leve(placa_limpa(P, t)))
    L.pd = _padrao_leve(P)
    return L


def _encolher(P, de, para):
    return rodar(FF + ["-y", "-threads", str(FIOS), "-i", str(de), "-an", "-vf", f"scale={previa.LARGURA}:{previa.ALTURA}:flags=fast_bilinear"]
                 + CODIFICAR + list(P.pd.codificacao.cor) + ["-threads", str(FIOS), str(para)]).returncode == 0


def _comando(P, cmd):
    if sum(NO_FIM in str(a) for a in cmd) != 1:
        raise ErroDeMontagem("clipe leve: o filtro do clipe mudou de forma e nao sei onde encolher")
    curto = [re.sub(re.escape(NO_FIM) + "$", f",scale={previa.LARGURA}:{previa.ALTURA}:flags=fast_bilinear{NO_FIM}", str(a)) for a in cmd]
    fim = curto.index("[v]", curto.index("-map")) + 1
    return curto[:fim] + CODIFICAR + list(P.pd.codificacao.cor) + ["-threads", str(FIOS)]


def _mapa_leve(P, p, destino):
    L, fps = reduzido(P, p), P.pd.quadro.fps
    base, dono = compor.base_e_dono(L, p)
    if base.pronto:
        base.pronto = MapaLeve(L, base.pronto.mapa)
    entrada, saida = _abrir(L.pd, P.fontes[p["fonte"]].video, int(p["f0"] * 1e6 / fps) / 1e6, p["n"]), _escritor(L.pd, destino)
    try:
        for i in range(p["n"]):
            y = _ler_i420(entrada)
            if y is None:
                break
            pronto = compor.compor(base.quadro(p["t"] + i / fps, (p["f0"] + i) / fps), (None, None), _dono_leve(P, L, dono, y) if dono else None)
            saida.stdin.write(cv2.cvtColor(pronto, cv2.COLOR_RGB2YUV_I420))
        saida.stdin.close()
    except BrokenPipeError:
        pass
    finally:
        fechar_rgb(entrada)
        base.fechar()
    return saida.wait() == 0


def _por_inteiro(P, p, destino, fazer):
    grande = destino.with_suffix(".inteiro.mp4")
    try:
        return fazer(P, p, grande) and _encolher(P, grande, destino)
    finally:
        grande.unlink(missing_ok=True)


def gravar(P, item, destino):
    p, arq, cmd = item
    pronto = P.trab / "clipes" / arq.name
    if pronto.exists():
        return _encolher(P, pronto, destino)
    if p.get("cob") is not None:
        return _por_inteiro(P, p, destino, gravar_cobertura)
    if cmd is None:
        return _por_inteiro(P, p, destino, compor.gravar_mapa) if p.get("mot") else _mapa_leve(P, p, destino)
    if p.get("mot"):
        return gravar_motion(P, p, _comando(P, cmd) + [str(destino)])
    return rodar(_comando(P, cmd) + [str(destino)]).returncode == 0
