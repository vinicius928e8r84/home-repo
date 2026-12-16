import functools

from PIL import Image

from scripts.video.montar import motion
from scripts.video.montar.base import ErroDeMontagem, caminho_de


def _texto(d, raiz):
    return motion.texto(d["texto"], d.get("tamanho", 34), d.get("cor", "branco"), d.get("peso", 650))


def _caixa(d, raiz):
    estilo = {k: d[k] for k in ("raio", "traco", "recheio", "peso", "cor_do_texto") if k in d}
    return motion.caixa((d["largura"], d["altura"]), d.get("cor", "roxo"), d.get("texto"), {"tam": d.get("tamanho", 34), **estilo})


def _etiqueta(d, raiz):
    return motion.etiqueta(d["texto"], d.get("cor", "roxo"), d.get("tamanho", 27), d.get("altura", 52))


@functools.lru_cache(maxsize=4)
def _aberta(caminho):
    Image.MAX_IMAGE_PIXELS = None
    return Image.open(caminho).convert("RGB")


def _imagem(d, raiz):
    im = _aberta(str(caminho_de(raiz, d["arquivo"])))
    if "recorte" in d:
        im = im.crop(tuple(d["recorte"]))
    if "largura" in d:
        im = im.resize((d["largura"], d.get("altura", round(d["largura"] * im.height / im.width))), Image.LANCZOS)
    if "raio" in d:
        return motion.redondo(im, d["raio"], d.get("borda"), d.get("traco", 4))
    return im.convert("RGBA")


def _linha(d, raiz):
    return motion.linha((d["largura"], d["altura"]), d["pontos"], d.get("cor", "cinza"), d.get("traco", 4))


def _risco(d, raiz):
    w, h, m = d["largura"], d["altura"], d.get("margem", [70, 30])
    return motion.linha((w, h), [[(m[0], m[1]), (w - m[0], h - m[1])], [(m[0], h - m[1]), (w - m[0], m[1])]], d.get("cor", "vermelho"), d.get("traco", 9))


def _barra(d, raiz):
    return Image.new("RGBA", (d["largura"], d["altura"]), motion.cor(d.get("cor", "roxo")) + (round(255 * d.get("alfa", 1.0)),))


def _forma(d, raiz):
    return motion.forma(d["tamanho"], d.get("raio", 0), d.get("fundo", "fundo"), d["poligonos"], d.get("lado"))


def _cartao(d, raiz):
    lado, borda = d.get("lado", 150), d.get("margem", 40)
    icone = _forma({**d["icone"], "lado": lado}, raiz)
    nome = motion.texto(d["titulo"], d.get("tamanho", 50), "branco", 700)
    sub = motion.texto(d["sub"], d.get("tamanho_sub", 26), "cinza", 600)
    w, h = borda + lado + 30 + max(nome.width, sub.width) + borda, lado + 60
    im = motion.caixa((w, h), d.get("cor", "roxo"), estilo={"raio": 22, "traco": 4, "recheio": d.get("recheio", [14, 13, 16])})
    im.putalpha(im.getchannel("A").point(lambda v: int(v * d.get("alfa", 0.94))))
    im.alpha_composite(icone, (borda, 30))
    im.alpha_composite(nome, (borda + lado + 30, 52))
    im.alpha_composite(sub, (borda + lado + 30, 52 + nome.height + 16))
    return im


FEITORES = {"texto": _texto, "caixa": _caixa, "etiqueta": _etiqueta, "imagem": _imagem, "linha": _linha, "risco": _risco, "barra": _barra,
            "forma": _forma, "cartao": _cartao}


def imagem_de(d, raiz):
    feitor = FEITORES.get(d.get("tipo"))
    if feitor is None:
        raise ErroDeMontagem(f"motion: tipo de desenho desconhecido {d.get('tipo')!r}; os que existem: {', '.join(sorted(FEITORES))}, etiquetas, video")
    return feitor(d, raiz)


def fileira(d):
    x0, y = d["x"], d["y"]
    x, out = x0, []
    alto, tam = d.get("altura", 52), d.get("tamanho", 27)
    for item in d["itens"]:
        w = motion.texto(item["texto"], tam, "branco", 600).width + round(alto * 0.65)
        if x + w > x0 + d.get("largura", 900):
            x, y = x0, y + round(alto * 1.2)
        comum = {k: d[k] for k in ("sai", "efeito", "dur") if k in d}
        out.append({"tipo": "etiqueta", "cor": d.get("cor", "roxo"), "altura": alto, "tamanho": tam, "efeito": "pop", "dur": 0.32, **comum, **item, "x": x, "y": y})
        x += w + round(alto * 0.23)
    return out
