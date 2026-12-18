import json
from pathlib import Path

import numpy as np
from scipy import ndimage

from scripts.video.montar.base import ErroDeMontagem, caminho_de, dizer, par
from scripts.video.montar.imagem import quadros


def _maior(mov, canto, masc):
    rot, n = ndimage.label(ndimage.binary_dilation(masc, iterations=4))
    if n == 0:
        return None, None
    pesos = ndimage.sum(mov & canto, rot, index=range(1, n + 1))
    if pesos.max() < 150:
        return None, None
    d = rot == 1 + int(np.argmax(pesos))
    ys, xs = np.where(d)
    return d, [int(xs.min()) * 2, int(ys.min()) * 2, int(xs.max() + 1) * 2, int(ys.max() + 1) * 2]


def _mascaras(q, pintar):
    fundo = int(np.bincount(q[len(q) // 2].ravel(), minlength=256).argmax())
    med = np.median(q, axis=0)
    mov = (q.max(0).astype(int) - q.min(0)) > 16
    tinta = np.abs(med - fundo) > 5
    for x0, y0, x1, y1 in pintar:
        mov[y0 // 2:(y1 + 1) // 2, x0 // 2:(x1 + 1) // 2] = False
        tinta[y0 // 2:(y1 + 1) // 2, x0 // 2:(x1 + 1) // 2] = False
    return fundo, mov, tinta


def _perfil(d, altura):
    perfil = []
    for y in range(0, d.shape[0], 10):
        xs = np.where(d[y:y + 10].any(axis=0))[0]
        if len(xs):
            perfil.append([y * 2, min(altura, (y + 10) * 2), int(xs.min()) * 2, int(xs.max() + 1) * 2])
    return perfil


def _caixa_do_dono(dono, largura, altura):
    return [max(0, par(dono[0] - 6)), max(0, par(dono[1] - 6)), min(largura, par(dono[2] + 6)),
            altura if dono[3] > altura - 40 else min(altura, par(dono[3] + 6))]


def _tamanho(r, perfil):
    x0, y0, x1, y1 = r
    return sum(max(0, min(y1, b) - max(y0, a)) * max(0, min(x1, xb) - max(x0, xa)) for a, b, xa, xb in perfil)


def _afastado(dono, perfil, linha):
    x0, y0, x1, y1 = dono
    ox0, oy0, ox1, oy1 = max(x0, linha[0]), max(y0, linha[1]), min(x1, linha[2]), min(y1, linha[3])
    if ox0 >= ox1 or oy0 >= oy1 or linha[0] >= x0 and linha[1] >= y0 and linha[2] <= x1 and linha[3] <= y1:
        return dono
    cortes = [[ox1 + ox1 % 2, y0, x1, y1], [x0, y0, ox0 - ox0 % 2, y1], [x0, oy1 + oy1 % 2, x1, y1], [x0, y0, x1, oy0 - oy0 % 2]]
    cortes = [c for c in cortes if c[2] > c[0] and c[3] > c[1]]
    return max(cortes, key=lambda c: _tamanho(c, perfil)) if cortes else dono


def _cortada(dono, linha):
    x0, y0, x1, y1 = dono
    cruza = max(x0, linha[0]) < min(x1, linha[2]) and max(y0, linha[1]) < min(y1, linha[3])
    return cruza and not (linha[0] >= x0 and linha[1] >= y0 and linha[2] <= x1 and linha[3] <= y1)


def sem_linha_cortada(dono, perfil, linhas):
    while True:
        novo = dono
        for linha in linhas:
            novo = _afastado(novo, perfil, linha)
        if novo == dono:
            break
        dono = novo
    for linha in linhas:
        if _cortada(dono, linha):
            raise ErroDeMontagem(f"caixa do dono {dono} cruza a linha {linha} e nao ha recorte que a deixe inteira fora")
    return dono


def linhas_da_cena(P, t):
    r = P.cenas[t["cena"]].get("revelar", {})
    return [e["caixa"] for e in r.get("elementos", [])]


def medir(pd, video, janela, pintar=()):
    q0 = pd.quadro
    largura, altura = q0.largura, q0.altura
    q = quadros(pd, video, (janela[0], max(janela[1], 1.0)), (2, largura // 2, altura // 2))
    if len(q) < 2:
        q = np.concatenate([q, q])
    fundo, mov, tinta = _mascaras(q, pintar)
    canto = np.zeros_like(mov)
    canto[altura // 4:, largura // 4:] = True
    d, dono = _maior(mov, canto, tinta | mov)
    solto = dono is not None and dono[2] - dono[0] <= 660 and dono[3] - dono[1] <= 500
    if dono is not None and not solto:
        d, dono = _maior(mov, canto, mov & canto)
    desenho, perfil = tinta & ~mov, []
    if d is not None:
        desenho &= ~d
        perfil = _perfil(d, altura)
        dono = _caixa_do_dono(dono, largura, altura)
    return {"fundo": fundo, "dono": dono, "solto": bool(solto), "desenho": desenho, "perfil": perfil}


def destino(dono, z, largura):
    x0, y0, x1, y1 = dono
    w, h = par((x1 - x0) * z), par((y1 - y0) * z)
    x = par(min(max(0, (x0 + x1) / 2 - w / 2), largura - w))
    return [x, y1 - h, x + w, y1]


def desloca(ref, m):
    ref, m = ref.copy(), m.copy()
    for x in (ref, m):
        x[:12], x[-12:], x[:, :30], x[:, -30:] = False, False, False, False
    c = np.fft.irfft2(np.conj(np.fft.rfft2(ref.astype(np.float32))) * np.fft.rfft2(m.astype(np.float32)), s=ref.shape)
    iy, ix = np.unravel_index(int(np.argmax(c)), c.shape)
    h, w = ref.shape
    dy, dx = (iy if iy < h / 2 else iy - h), (ix if ix < w / 2 else ix - w)
    return int(dx) * 2, int(dy) * 2, float(c.max() / max(1.0, min(ref.sum(), m.sum())))


def pintar_de(P, video):
    return [c for nome, cs in P.cfg.get("pintar", {}).items() if nome in Path(video).name for c in cs]


def referencia_da_cena(P, t):
    return P.cenas[t["cena"]].get("revelar", {}).get("referencia")


def chave_do_trecho(P, t):
    r = referencia_da_cena(P, t)
    return f"{t['fonte']}:{t['inicio']:.2f}:{t['fim']:.2f}:{json.dumps(r, sort_keys=True)}:{json.dumps(linhas_da_cena(P, t))}"


def _desenho_da_referencia(P, r, refs):
    cr = json.dumps(r, sort_keys=True)
    if cr not in refs:
        refs[cr] = medir(P.pd, caminho_de(P.raiz, r["arquivo"]), (r["t"], r.get("dur", 3.0)), pintar_de(P, r["arquivo"]))["desenho"]
    return refs[cr]


def _entrada(P, t, refs):
    f, r = P.fontes[t["fonte"]], referencia_da_cena(P, t)
    m = medir(P.pd, f.video, (t["inicio"], t["fim"] - t["inicio"]), pintar_de(P, f.video))
    dono = m["dono"] and sem_linha_cortada(m["dono"], m["perfil"], linhas_da_cena(P, t))
    e = {"fundo": m["fundo"], "dono": dono, "perfil": m["perfil"], "zoom_ok": False, "dx": 0, "dy": 0, "nota": None}
    if dono and m["solto"]:
        x0, y0, x1, y1 = [v // 2 for v in destino(dono, max(P.pd.zoom.niveis), P.pd.quadro.largura)]
        e["zoom_ok"] = bool(int(m["desenho"][y0:y1, x0:x1].sum()) * 4 <= P.pd.zoom.em_cima_max)
    if r:
        e["dx"], e["dy"], e["nota"] = desloca(_desenho_da_referencia(P, r, refs), m["desenho"])
    return e


def _linha(t, e):
    nota = e["nota"] if e["nota"] is None else round(e["nota"], 2)
    sim = "sim" if e["zoom_ok"] else "nao"
    return f"  {t['i']:3d} cena {t['cena']} {t['fonte'][-19:]} dono {e['dono']} zoom {sim} desloc {e['dx']:+d},{e['dy']:+d} nota {nota}"


def geo(P, falar=True):
    if getattr(P, "_geo", None) is not None and not falar:
        return P._geo
    g = json.loads(P.geo_arq.read_text()) if P.geo_arq.exists() else {}
    refs, mudou = {}, False
    for t in P.trechos:
        if P.telas[t["tela"]].get("zoom") != "dono" or chave_do_trecho(P, t) in g:
            continue
        e = _entrada(P, t, refs)
        g[chave_do_trecho(P, t)], mudou = e, True
        if falar:
            dizer(_linha(t, e), flush=True)
    if mudou:
        P.trab.mkdir(parents=True, exist_ok=True)
        P.geo_arq.write_text(json.dumps(g, indent=1), encoding="utf-8")
    P._geo = g
    return g


def geo_do(P, t):
    return geo(P, falar=False).get(chave_do_trecho(P, t))
