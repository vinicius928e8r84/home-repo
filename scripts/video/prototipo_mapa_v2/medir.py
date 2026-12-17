import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from scripts.video.prototipo_mapa_v2 import clipe, variantes

CORES = {"black": (242, 242, 242), "grey": (147, 152, 176), "violet": (174, 62, 201), "orange": (247, 103, 7), "green": (9, 146, 104), "red": (224, 49, 49)}
RECHEIO = {"black": (1, 4, 3), "grey": (24, 25, 30), "violet": (52, 41, 56), "orange": (59, 46, 39), "green": (37, 50, 49), "red": (56, 39, 38)}
SEMI = (1, 4, 3)
MOVIMENTO = {"a": False, "b": True, "c": True}
RECHEIOS = ("none", "semi", "solid", "fill")
TRACO_PX = {"s": 2.0, "m": 3.5, "l": 5.0, "xl": 10.0}
TITULO_PX = 40
MINIMOS = {"traco_px": 4.0, "letra_px": 26.0, "contraste_leitura": 4.5, "contraste_titulo": 3.0, "fundo_tolerancia": 2, "fantasma_tolerancia": 6.0}


def luz(c):
    v = [x / 255 for x in c]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contraste(a, b):
    la, lb = sorted((luz(a), luz(b)))
    return (lb + 0.05) / (la + 0.05)


def atras_de(forma, caixas):
    cor = clipe.FUNDO
    for c in caixas:
        p = c["props"]
        w, h = (p["w"], p["h"]) if "w" in p else (c["meta"]["w"], c["meta"]["h"])
        if c is not forma and c["x"] <= forma["x"] + 4 <= c["x"] + w and c["y"] <= forma["y"] + 4 <= c["y"] + h:
            cor = {"solid": RECHEIO[p["color"]], "semi": SEMI, "fill": CORES[p["color"]]}.get(p["fill"], cor)
    return cor


def do_desenho(mapa):
    caixas = [f for f in mapa.formas if f["type"] in ("geo", "draw")]
    tracos, letras, leitura, titulo = [], [], [], []
    for f in mapa.formas:
        p = f["props"]
        if f["type"] in ("geo", "arrow", "draw"):
            tracos.append((TRACO_PX[p["size"]] + (f["type"] == "draw")) * p["scale"])
        if f["type"] in ("arrow", "draw"):
            continue
        com_letra = f["type"] == "text" or p["richText"]["content"][0].get("content")
        if not com_letra:
            continue
        px = (variantes.TEXTO_PX if f["type"] == "text" else variantes.ROTULO_PX)[p["size"]] * p["scale"]
        if f["type"] == "text":
            razao = contraste(CORES[p["color"]], atras_de(f, caixas))
        else:
            razao = contraste(CORES["black"], {"solid": RECHEIO[p["color"]], "semi": SEMI, "fill": CORES[p["color"]]}[p["fill"]])
        letras.append(px)
        (titulo if px >= TITULO_PX else leitura).append(razao)
    return {"traco_px": round(min(tracos), 2), "letra_px": round(min(letras), 1), "contraste_leitura": round(min(leitura), 2), "contraste_titulo": round(min(titulo), 2)}


def fora_do_padrao(mapa):
    fora = set()
    for f in mapa.formas:
        p = f["props"]
        if p["color"] not in CORES:
            fora.add(f"cor {p['color']}")
        if p.get("fill", "none") not in RECHEIOS:
            fora.add(f"recheio {p['fill']}")
        if p.get("font", "draw") != "draw" or (f["type"] == "geo" and p["dash"] != "draw"):
            fora.add("traço ou letra que não é à mão")
    return sorted(fora)


def quadro(video, n):
    cmd = ["ffmpeg", "-v", "error", "-threads", "2", "-ss", f"{n / clipe.FPS:.4f}", "-i", str(video), "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    b = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    return np.frombuffer(b, np.uint8).reshape(clipe.A, clipe.L, 3).astype(np.int16)


def do_clipe(pasta, movimento, video, atual):
    v, dono = clipe.Variante(pasta, movimento), clipe.mascara_do_dono()
    antes = round((clipe.ANTES[1] - clipe.ANTES[0]) * clipe.FPS)
    n_mapa = round((clipe.MAPA[1] - clipe.MAPA[0]) * clipe.FPS)
    pior = 0.0
    for p in v.pecas:
        if p["t"] < clipe.MAPA[0]:
            continue
        alfa = np.zeros((clipe.A, clipe.L), bool)
        x, y = p["xy"]
        alfa[y:y + p["img"].size[1], x:x + p["img"].size[0]] = np.asarray(p["img"].getchannel("A")) > 200
        alfa &= ~dono
        n = int((p["t"] - clipe.MAPA[0]) * clipe.FPS) - 1
        esperado = v.quadro(clipe.MAPA[0] + n / clipe.FPS).astype(np.int16)
        pior = max(pior, float(np.abs(quadro(video, antes + n) - esperado).max(2)[alfa].mean()))
    mapa, motion = quadro(video, antes + n_mapa - 3), quadro(video, antes + n_mapa + clipe.FUSAO + 40)
    livre = ~dono
    a, b, c, d = clipe.SOBRA[1]
    livre[a:b, c:d] = False
    sobra = float(np.abs(motion - quadro(atual, antes + n_mapa + clipe.FUSAO + 40)).max(2)[livre].mean())
    return {"fantasma_antes": round(pior, 2), "fantasma_depois": round(sobra, 2),
            "fundo_mapa": [int(x) for x in np.median(mapa.reshape(-1, 3), 0)], "fundo_motion": [int(x) for x in np.median(motion.reshape(-1, 3), 0)]}


def julgar(m):
    falhas = []
    if m["fora_do_padrao"]:
        falhas.append(f"fora do padrão: {', '.join(m['fora_do_padrao'])}")
    for chave in ("traco_px", "letra_px", "contraste_leitura", "contraste_titulo"):
        if m[chave] < MINIMOS[chave]:
            falhas.append(f"{chave} {m[chave]} abaixo de {MINIMOS[chave]}")
    if max(abs(a - b) for a, b in zip(m["fundo_mapa"], m["fundo_motion"])) > MINIMOS["fundo_tolerancia"]:
        falhas.append(f"fundo do mapa {m['fundo_mapa']} difere do fundo do motion {m['fundo_motion']}")
    for chave in ("fantasma_antes", "fantasma_depois"):
        if m[chave] > MINIMOS["fantasma_tolerancia"]:
            falhas.append(f"{chave} {m[chave]} acima de {MINIMOS['fantasma_tolerancia']}")
    return falhas


def medir(letra, saida, clipes):
    visto = do_clipe(saida / letra, MOVIMENTO.get(letra, False), clipes / f"variante-{letra}.mp4", clipes / "atual.mp4")
    m = {"variante": letra, **do_desenho(variantes.montar(letra)), "fora_do_padrao": fora_do_padrao(variantes.montar(letra)), **visto}
    return {**m, "falhas": julgar(m)}


def gravar(saida, clipes):
    tudo = [medir(letra, saida, clipes) for letra in MOVIMENTO]
    (clipes / "medidas.json").write_text(json.dumps({"minimos": MINIMOS, "variantes": tudo}, indent=1, ensure_ascii=False))
    return tudo


if __name__ == "__main__":
    sys.stdout.write(json.dumps(gravar(Path(sys.argv[1]), Path(sys.argv[2])), indent=1, ensure_ascii=False) + "\n")
