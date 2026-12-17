import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTE = Path(__file__).resolve().parents[1] / "fontes-tipo" / "ShantellSans.ttf"
CORES = {"branco": (242, 242, 242), "cinza": (147, 152, 176), "roxo": (174, 62, 201), "laranja": (247, 103, 7), "verde": (9, 146, 104),
         "vermelho": (224, 49, 49), "azul": (79, 114, 252), "fundo": (12, 12, 12)}
RECHEIO = {"roxo": (52, 41, 56), "verde": (37, 50, 49), "vermelho": (56, 39, 38), "laranja": (59, 46, 39), "azul": (38, 45, 64),
           "branco": (1, 4, 3), "cinza": (24, 25, 30)}
EFEITOS = ("sobe", "esq", "dir", "pop", "traco", "some")
SUPER = 3


def cor(c):
    return CORES[c] if isinstance(c, str) else tuple(c)


def recheio(c):
    return RECHEIO.get(c, (20, 20, 22)) if isinstance(c, str) else tuple(int(v * 0.22 + 9) for v in c)


def fonte(tam, peso=650):
    f = ImageFont.truetype(str(FONTE), tam)
    f.set_variation_by_axes([peso, 100, 0, 0])
    return f


def texto(s, tam, c="branco", peso=650):
    f, rgb = fonte(tam, peso), cor(c)
    x0, y0, x1, y1 = f.getbbox(s)
    im = Image.new("RGBA", (x1 - x0 + 8, y1 - y0 + 8), rgb + (0,))
    ImageDraw.Draw(im).text((4 - x0, 4 - y0), s, font=f, fill=rgb + (255,))
    return im


def caixa(tamanho, c, rotulo=None, estilo=None):
    w, h = tamanho
    e = {"tam": 34, "raio": 16, "traco": 5, "recheio": None, "peso": 650, **(estilo or {})}
    k, rgb = SUPER, cor(c)
    dentro = tuple(e["recheio"]) if e["recheio"] else recheio(c)
    im = Image.new("RGBA", (w * k, h * k), rgb + (0,))
    ImageDraw.Draw(im).rounded_rectangle((k, k, w * k - k - 1, h * k - k - 1), e["raio"] * k, fill=dentro + (255,), outline=rgb + (255,), width=e["traco"] * k)
    im = im.resize((w, h), Image.LANCZOS)
    if rotulo:
        t = texto(rotulo, e["tam"], e.get("cor_do_texto", "branco"), e["peso"])
        im.alpha_composite(t, ((w - t.width) // 2, (h - t.height) // 2))
    return im


def etiqueta(rotulo, c, tam=27, alto=52):
    t = texto(rotulo, tam, "branco", 600)
    im = caixa((t.width + round(alto * 0.65), alto), c, estilo={"raio": round(alto * 0.27), "traco": max(2, round(alto * 0.06))})
    im.alpha_composite(t, ((im.width - t.width) // 2, (alto - t.height) // 2))
    return im


def molde(tamanho, raio, borda=None, traco=4):
    k = SUPER
    w, h = tamanho
    masc = Image.new("L", (w * k, h * k), 0)
    ImageDraw.Draw(masc).rounded_rectangle((0, 0, w * k - 1, h * k - 1), raio * k, fill=255)
    b = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    if borda:
        ImageDraw.Draw(b).rounded_rectangle((k, k, w * k - k - 1, h * k - k - 1), raio * k, outline=cor(borda) + (255,), width=traco * k)
    return masc.resize((w, h), Image.LANCZOS), b.resize((w, h), Image.LANCZOS)


def redondo(im, raio, borda=None, traco=4):
    masc, b = molde(im.size, raio, borda, traco)
    out = im.convert("RGBA")
    out.alpha_composite(b)
    out.putalpha(masc)
    return out


def linha(tamanho, pontos, c="cinza", traco=4):
    im = Image.new("RGBA", tuple(tamanho), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for seq in pontos:
        d.line([tuple(p) for p in seq], fill=cor(c) + (255,), width=traco)
    return im


def forma(tamanho, poligonos, estilo=None):
    e = {"raio": 0, "fundo": "fundo", "lado": None, **(estilo or {})}
    k = 4
    w, h = tamanho
    lado = e["lado"] or w
    im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), e["raio"] * k, fill=cor(e["fundo"]) + (255,))
    for p in poligonos:
        d.polygon([(x * k, y * k) for x, y in p["pontos"]], fill=cor(p["cor"]) + (255,))
    return im.resize((lado, round(lado * h / w)), Image.LANCZOS)


def suave(p):
    p = min(max(p, 0.0), 1.0)
    return 1 - (1 - p) ** 3


def volta(p):
    p = min(max(p, 0.0), 1.0)
    c = 1.70158
    return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2


def entrada(img, efeito, p):
    w, h = img.size
    if p >= 1:
        return img, 0.0, 0.0, 1.0, 1.0
    if efeito == "sobe":
        return img, 0.0, 28 * (1 - suave(p)), suave(p * 1.4), 1.0
    if efeito == "esq":
        return img, -56 * (1 - suave(p)), 0.0, suave(p * 1.4), 1.0
    if efeito == "dir":
        return img, 56 * (1 - suave(p)), 0.0, suave(p * 1.4), 1.0
    if efeito == "pop":
        return img, 0.0, 0.0, suave(p * 2.5), 0.6 + 0.4 * volta(p)
    if efeito == "traco":
        return img.crop((0, 0, max(1, int(w * (p * p * (3 - 2 * p)))), h)), 0.0, 0.0, 1.0, 1.0
    return img, 0.0, 0.0, suave(p), 1.0


def pulso(t, pulsos, dur=0.5, forca=0.07):
    s = 1.0
    for tp in pulsos:
        if 0 <= t - tp < dur:
            s *= 1 + forca * math.sin(math.pi * (t - tp) / dur)
    return s


def nivel(t, niveis):
    if not niveis:
        return 1.0
    if t <= niveis[0][0]:
        return niveis[0][1]
    for (ta, va), (tb, vb) in zip(niveis, niveis[1:]):
        if t < tb:
            return va + (vb - va) * (t - ta) / max(1e-6, tb - ta)
    return niveis[-1][1]
