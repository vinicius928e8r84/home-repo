import base64
import json
import math
import struct
from pathlib import Path

LINHA_DE_LETRA = 4 / 3


def ler(caminho):
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def todas(documento):
    return [r for r in documento.get("records", []) if r.get("typeName") == "shape"]


def molduras(documento):
    return [f for f in todas(documento) if f["type"] == "frame"]


def quadros(documento):
    return [r for r in documento.get("records", []) if r.get("typeName") == "page"]


def ancora(forma):
    return forma.get("meta", {}).get("papel") == "ancora"


def pecas(documento, quadro=None):
    formas = [f for f in todas(documento) if f["type"] != "frame" and not ancora(f)]
    return formas if quadro is None else [f for f in formas if f.get("parentId") == quadro["id"]]


def soltas(documento):
    ids = {q["id"] for q in quadros(documento)}
    return [f for f in pecas(documento) if f.get("parentId") not in ids]


def texto(forma):
    props = forma["props"]
    paragrafos = (props.get("richText") or {}).get("content") or []
    linhas = ["".join(no.get("text", "") for no in p.get("content") or []) for p in paragrafos]
    return (" ".join(linhas) or props.get("text") or "").strip()


def nome(forma):
    escrito = texto(forma)
    return f"'{escrito}'" if escrito else f"{forma['type']} em ({round(forma['x'])}, {round(forma['y'])})"


def pontos_do_trecho(trecho):
    if "path" not in trecho:
        return [(p["x"], p["y"]) for p in trecho.get("points") or []]
    bruto = base64.b64decode(trecho["path"])
    x, y = struct.unpack("<ff", bruto[:8])
    achados = [(x, y)]
    for dx, dy in struct.iter_unpack("<ee", bruto[8:]):
        x, y = x + dx, y + dy
        achados.append((x, y))
    return achados


def pontos(forma):
    props = forma["props"]
    if forma["type"] == "draw":
        soltos = [p for trecho in props.get("segments") or [] for p in pontos_do_trecho(trecho)]
        return [(x * props.get("scaleX", 1), y * props.get("scaleY", 1)) for x, y in soltos]
    if forma["type"] == "arrow":
        return [(props[ponta]["x"], props[ponta]["y"]) for ponta in ("start", "end")]
    if forma["type"] == "line":
        return [(p["x"], p["y"]) for p in (props.get("points") or {}).values()]
    return []


def letra_px(forma, estilo):
    props = forma["props"]
    if not texto(forma) or props.get("size") not in estilo["letra_px"]:
        return None
    tabela = estilo["letra_px"] if forma["type"] == "text" else estilo["rotulo_px"]
    return tabela[props["size"]] * props.get("scale", 1)


def traco_px(forma, estilo):
    props = forma["props"]
    if forma["type"] == "text" or props.get("size") not in estilo["traco_px"]:
        return None
    extra = estilo["traco_do_contorno"] if forma["type"] == "draw" else 0
    return (estilo["traco_px"][props["size"]] + extra) * props.get("scale", 1)


def caixa_do_texto(forma, estilo):
    props, px = forma["props"], letra_px(forma, estilo) or 0
    if "caixa" in forma.get("meta", {}):
        return tuple(forma["meta"]["caixa"])
    if props.get("autoSize", True):
        return (len(texto(forma)) * px * estilo["largura_estimada"], px * LINHA_DE_LETRA)
    largura = props["w"] * props.get("scale", 1)
    linhas = max(1, math.ceil(len(texto(forma)) * px * estilo["largura_estimada"] / max(largura, 1)))
    return (largura, px * LINHA_DE_LETRA * linhas)


def caixa(forma, estilo):
    props = forma["props"]
    if forma["type"] == "text":
        return (forma["x"], forma["y"], *caixa_do_texto(forma, estilo))
    achados = pontos(forma)
    if not achados:
        return (forma["x"], forma["y"], props.get("w", 0), props.get("h", 0))
    xs, ys = [p[0] for p in achados], [p[1] for p in achados]
    return (forma["x"] + min(xs), forma["y"] + min(ys), max(xs) - min(xs), max(ys) - min(ys))


def fechada(forma):
    props = forma["props"]
    if forma["type"] == "geo":
        return props.get("geo", "rectangle") == "rectangle"
    return forma["type"] == "draw" and bool(props.get("isClosed"))


def raio(forma, estilo):
    achados = pontos(forma)
    if forma["type"] != "draw" or len(achados) < 3:
        return 0.0
    _, _, w, h = caixa(forma, estilo)
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(achados, achados[1:] + achados[:1]))) / 2
    return math.sqrt(max(w * h - area, 0) / (4 - math.pi)) / h if h else 0.0


def luz(cor):
    canais = [c / 255 for c in cor]
    canais = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
    return 0.2126 * canais[0] + 0.7152 * canais[1] + 0.0722 * canais[2]


def contraste(a, b):
    escura, clara = sorted((luz(a), luz(b)))
    return (clara + 0.05) / (escura + 0.05)


def recheio(forma, estilo):
    props = forma["props"]
    if props.get("fill", "none") == "none":
        return None
    return estilo["recheios"].get(props.get("color"))


def atras(forma, vizinhas, estilo):
    cor = estilo["fundo"]["rgb"]
    if forma["type"] != "text":
        return recheio(forma, estilo) or cor
    for outra in vizinhas:
        x, y, w, h = caixa(outra, estilo)
        dentro = x <= forma["x"] + 4 <= x + w and y <= forma["y"] + 4 <= y + h
        if outra is not forma and fechada(outra) and dentro:
            cor = recheio(outra, estilo) or cor
    return cor


def cor_da_letra(forma):
    props = forma["props"]
    return props.get("color") if forma["type"] == "text" else props.get("labelColor", "black")
