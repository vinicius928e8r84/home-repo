import json
import subprocess
import threading

from PIL import Image, ImageDraw

from scripts.video.montar.base import FF, ErroDeMontagem, caminho_de, sem_perda
from scripts.video.montar.fundo import imagem_no_fundo
from scripts.video.montar.imagem import DE_RGB
from scripts.video.montar.tempo import alfa_do_elemento, deixa, fim_das_cenas, janela_da_cobertura, palavras_em

IMAGENS, TRAVA = {}, threading.Lock()
MARGEM = 1500


def _elementos(pal, c, rv):
    els = []
    for e in c.get("elementos", []):
        te = deixa(pal, c["cena"], e["na"], e.get("vez", 1))
        if te is None:
            raise ErroDeMontagem(f"mapa em tela cheia: a deixa {e['na']!r} nao e dita na cena {c['cena']}")
        els.append({"caixa": e["caixa"], "t": te - rv.adianto, "alfa": alfa_do_elemento(e, rv.apagado)})
    return els


def _cobertura(P, c, contexto):
    pal, fim_cena, fim_trecho = contexto
    a, b = janela_da_cobertura(pal, c, fim_cena, P.pd)
    n = c.get("ate_trecho")
    if n is not None and n not in fim_trecho:
        raise ErroDeMontagem(f"mapa em tela cheia: o trecho {n} (ate_trecho) nao esta no corte")
    b = b if n is None else fim_trecho[n]
    return {"imagem": str(caminho_de(P.raiz, c["imagem"])), "de_caixa": c["de_caixa"], "para_caixa": c.get("para_caixa", c["de_caixa"]),
            "a": a, "b": b, "els": _elementos(pal, c, P.pd.revelacao), "tela": c.get("tela", "mapa"), "fundo": c.get("fundo", [12, 12, 12]),
            "pintar": c.get("pintar", [])}


def _partir(segs, i, borda, fps):
    s = segs[i]
    q = int(round((borda - s["t"]) * fps))
    if 0 < q < s["n"]:
        resto = dict(s, f0=s["f0"] + q, n=s["n"] - q, t=s["t"] + q / fps)
        s["n"], s["fim"] = q, "c"
        segs.insert(i + 1, resto)


def _marcar_pecas(P, segs):
    fps = P.pd.quadro.fps
    i = 0
    while i < len(segs):
        s = segs[i]
        for ci, c in enumerate(P.coberturas):
            for borda in (c["a"], c["b"]):
                _partir(segs, i, borda, fps)
            if c["a"] - 1e-6 <= s["t"] and s["t"] + s["n"] / fps <= c["b"] + 1e-6:
                s["cob"], s["tela"] = ci, c["tela"]
        i += 1


def cobrir(P, segs):
    P.coberturas = []
    cobs = P.cfg.get("coberturas", [])
    if not cobs:
        return
    fps = P.pd.quadro.fps
    contexto = (palavras_em(P, segs), fim_das_cenas(segs, fps), {s["k"] + 1: s["t"] + s["n"] / fps for s in segs})
    for c in cobs:
        P.coberturas.append(_cobertura(P, c, contexto))
    _marcar_pecas(P, segs)


def _mapa_com_margem(c, folga):
    caminho, fundo, pintar = c["imagem"], tuple(c["fundo"]), c["pintar"]
    chave = caminho + json.dumps([pintar, fundo, folga])
    with TRAVA:
        if chave not in IMAGENS:
            m0 = imagem_no_fundo(Image.open(caminho), fundo, folga).convert("RGB")
            im = Image.new("RGB", (m0.width + 2 * MARGEM, m0.height + 2 * MARGEM), fundo)
            for cx in pintar:
                ImageDraw.Draw(m0).rectangle(cx, fill=fundo)
            im.paste(m0, (MARGEM, MARGEM))
            IMAGENS[chave] = im
    return IMAGENS[chave]


def _caixa_em(P, c, u):
    q, z = P.pd.quadro, P.pd.zoom
    largura, altura = q.largura, q.altura
    alto = altura - z.rodape
    u = u * u * (3 - 2 * u)
    x0, y0, x1, y1 = [MARGEM + a + (b - a) * u for a, b in zip(c["de_caixa"], c["para_caixa"])]
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0), (y1 - y0)
    esc = min(largura / w, alto / h) / z.cobertura_z0 * (1 + z.cobertura_avanco * u)
    return cx - largura / 2 / esc, cy - alto / 2 / esc, cx + largura / 2 / esc, cy + (altura - alto / 2) / esc


def _revelar(im, c, estado):
    base, fundo = im.copy(), tuple(c["fundo"])
    for e, v in zip(c["els"], estado):
        if v < 1.0:
            x0, y0, x1, y1 = [k + MARGEM for k in e["caixa"]]
            rec = base.crop((x0, y0, x1, y1))
            base.paste(Image.blend(rec, Image.new("RGB", rec.size, fundo), e["alfa"] * (1.0 - v)), (x0, y0))
    return base


def _processo(P, destino_arq):
    q = P.pd.quadro
    entrada = ["-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{q.largura}x{q.altura}", "-r", str(q.fps), "-i", "-", "-an", "-vf", DE_RGB]
    return subprocess.Popen(FF + entrada + sem_perda(P.pd) + [str(destino_arq)], stdin=subprocess.PIPE)


def gravar_cobertura(P, p, destino_arq):
    c, q = P.coberturas[p["cob"]], P.pd.quadro
    im = _mapa_com_margem(c, P.pd.mapa.folga_do_fundo)
    proc = _processo(P, destino_arq)
    base, estado = None, None
    for i in range(p["n"]):
        t = p["t"] + i / q.fps
        est = tuple(round(min(1.0, max(0.0, (t - e["t"]) / P.pd.revelacao.duracao)), 3) for e in c["els"])
        if est != estado:
            base, estado = _revelar(im, c, est), est
        u = (t - c["a"]) / max(1e-6, c["b"] - c["a"])
        proc.stdin.write(base.resize((q.largura, q.altura), Image.LANCZOS, box=_caixa_em(P, c, min(1.0, max(0.0, u)))).tobytes())
    proc.stdin.close()
    return proc.wait() == 0
