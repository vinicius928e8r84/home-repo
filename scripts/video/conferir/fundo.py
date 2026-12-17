import numpy as np
from scipy import ndimage

from scripts.video.conferir.base import LIMITES, mmss

ABRE = np.ones((5, 5), bool)
PASSO = LIMITES["quadros"]["passo"]


def amostra(y):
    return np.ascontiguousarray(y[::PASSO, ::PASSO])


def moda(s):
    cont = np.bincount(s.ravel(), minlength=256)
    nivel = int(cont.argmax())
    return nivel, float(cont[nivel]) / s.size


def quadro_de_mapa(nivel, fracao):
    q = LIMITES["quadros"]
    return abs(nivel - q["mapa_nivel"]) <= q["mapa_folga"] and fracao >= q["mapa_fracao"]


def lisos(s):
    return ndimage.maximum_filter(s, size=3) == ndimage.minimum_filter(s, size=3)


def no_canto_do_dono(caixa):
    q = LIMITES["quadros"]
    return caixa[0] >= q["dono_x"] and caixa[3] >= q["dono_y"]


def borda_baixa(s, comp, nivel, sl):
    anel = ndimage.binary_dilation(comp, ABRE) & ~comp
    vizinho = s[sl][anel].astype(int)
    return float((np.abs(vizinho - nivel) <= LIMITES["fundo"]["delta_maximo"]).mean()) if len(vizinho) else 0.0


def regioes_do_nivel(s, liso, nivel, fundo):
    lim = LIMITES["fundo"]
    area_min = lim["area_px"] // PASSO**2
    aberto = ndimage.binary_opening(liso & (s == nivel), ABRE)
    rot, n = ndimage.label(aberto)
    achadas = []
    for i, sl in enumerate(ndimage.find_objects(rot), 1):
        comp = rot[sl] == i
        area = int(comp.sum())
        a, b = sl[0], sl[1]
        if area < area_min or min(a.stop - a.start, b.stop - b.start) < lim["lado_minimo"] // PASSO:
            continue
        caixa = [b.start * PASSO, a.start * PASSO, b.stop * PASSO, a.stop * PASSO]
        if no_canto_do_dono(caixa) or caixa == [0, 0, s.shape[1] * PASSO, s.shape[0] * PASSO]:
            continue
        pad = tuple(slice(max(x.start - 3, 0), x.stop + 3) for x in sl)
        dentro = np.zeros(s[pad].shape, bool)
        dentro[sl[0].start - pad[0].start:sl[0].stop - pad[0].start, sl[1].start - pad[1].start:sl[1].stop - pad[1].start] = comp
        piso = lim["borda_baixa_grande"] if area * PASSO**2 >= lim["grande_px"] else lim["borda_baixa"]
        if borda_baixa(s, dentro, nivel, pad) >= piso:
            achadas.append({"caixa": caixa, "nivel": nivel, "delta": nivel - fundo, "area": area * PASSO**2})
    return achadas


def regioes(s, fundo):
    lim = LIMITES["fundo"]
    liso = lisos(s)
    cont = np.bincount(s[liso].ravel(), minlength=256)
    area_min = lim["area_px"] // PASSO**2
    achadas = []
    for nivel in range(256):
        if cont[nivel] >= area_min and lim["tolerancia"] < abs(nivel - fundo) <= lim["delta_maximo"] and nivel >= lim["nivel_minimo"]:
            achadas += regioes_do_nivel(s, liso, nivel, fundo)
    return achadas


def sobreposicao(a, b):
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    dentro = max(x1 - x0, 0) * max(y1 - y0, 0)
    uniao = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - dentro
    return dentro / uniao if uniao else 0.0


def ligar(por_quadro, taxa):
    lim = LIMITES["fundo"]
    todas, abertas = [], []
    for k, achadas in por_quadro:
        for r in achadas:
            alvo = next((o for o in abertas if o["nivel"] == r["nivel"] and sobreposicao(o["ultima"], r["caixa"]) >= lim["sobreposicao"]), None)
            if alvo is None:
                alvo = {"ini": k, "nivel": r["nivel"], "delta": r["delta"], "caixa": r["caixa"], "area": r["area"]}
                abertas.append(alvo)
                todas.append(alvo)
            alvo.update(fim=k, ultima=r["caixa"])
            if r["area"] >= alvo["area"]:
                alvo.update(area=r["area"], caixa=r["caixa"])
        abertas = [o for o in abertas if k - o["fim"] <= lim["lacuna_quadros"]]
    return [{"t0": o["ini"] / taxa, "t1": (o["fim"] + 1) / taxa, "caixa": o["caixa"], "nivel": o["nivel"], "delta": o["delta"], "area": o["area"]} for o in todas]


def longas(achadas, taxa):
    return [a for a in achadas if a["t1"] - a["t0"] >= LIMITES["fundo"]["tempo_s"] - 0.5 / taxa]


def trechos(achadas, taxa):
    lim = LIMITES["fundo"]
    saida = []
    for a in sorted(longas(achadas, taxa), key=lambda a: a["t0"]):
        alvo = next((t for t in saida if t["fundo"] == a["nivel"] - a["delta"] and a["t0"] <= t["t1"] + lim["lacuna_quadros"] / taxa), None)
        if alvo is None:
            saida.append({"t0": a["t0"], "t1": a["t1"], "fundo": a["nivel"] - a["delta"], "regioes": [a]})
        else:
            alvo["t1"] = max(alvo["t1"], a["t1"])
            alvo["regioes"].append(a)
    return saida


def descrever(t):
    maior = max(t["regioes"], key=lambda a: a["area"])
    x0, y0, x1, y1 = maior["caixa"]
    mais = f" (e mais {len(t['regioes']) - 1} região(ões) no mesmo trecho)" if len(t["regioes"]) > 1 else ""
    return f"{mmss(t['t0'])}–{mmss(t['t1'])}: região de {x1 - x0}×{y1 - y0} px em ({x0}, {y0}) no nível {maior['nivel']}, e o fundo do mapa é {t['fundo']} ({maior['delta']:+d} níveis){mais}"


def conferir_fundo(c, varredura):
    nome = "fundo-unico: o mapa tem um fundo só"
    if not varredura["de_mapa"]:
        c.rel.sem_medida("fundo", nome, "nenhum quadro de mapa no vídeo")
        return
    achados = trechos(varredura["fundo"], varredura["taxa"])
    c.rel.trava("fundo", nome, [descrever(t) for t in achados], f"nenhuma região de outro cinza em {varredura['de_mapa']} quadros de mapa")
