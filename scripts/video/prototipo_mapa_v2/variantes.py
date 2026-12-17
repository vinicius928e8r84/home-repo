import base64
import json
import math
import struct
from pathlib import Path

AQUI = Path(__file__).resolve().parent
LARGURAS = AQUI / "larguras.json"
ESQUEMA = AQUI / "esquema.json"
QUADRO = "shape:mv2-quadro"
DIGITOS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
PARTES = [
    {"chave": "agents", "titulo": "Agents", "cor": "violet", "sub": "Who does the work.", "tags": []},
    {"chave": "triggers", "titulo": "Triggers", "cor": "orange",
     "sub": "Anything that can start work without you asking for it: an issue, a label, a clock. Every trigger is an accelerator.",
     "tags": ["issue", "label", "clock", "cron job", "another agent"]},
    {"chave": "brakes", "titulo": "Brakes", "cor": "green", "sub": "What keeps the garbage out: checks, automated review, human review.",
     "tags": ["checks", "review", "lint rules", "CI", "CD", "human review"]},
]
TEXTO_PX = {"s": 18, "m": 24, "l": 36, "xl": 44}
ROTULO_PX = {"s": 18, "m": 22, "l": 26, "xl": 32}
RAIO = 0.27


def rico(s):
    return {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": s}]} if s else {"type": "paragraph"}]}


def contorno(w, h, r):
    pts = [(r, 0.0)]
    for cx, cy, a0 in ((w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)):
        pts += [(cx + r * math.cos(math.radians(a0 + g)), cy + r * math.sin(math.radians(a0 + g))) for g in range(0, 91, 9)]
    pts.append((r, 0.0))
    denso = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        k = max(1, round(math.dist(a, b) / 3))
        denso += [(a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k) for i in range(1, k + 1)]
    passos = [struct.pack("<ee", b[0] - a[0], b[1] - a[1]) for a, b in zip(denso, denso[1:])]
    return base64.b64encode(struct.pack("<ff", *denso[0]) + b"".join(passos)).decode()


class Mapa:
    def __init__(self, nome, larguras):
        self.nome, self.larguras, self.formas, self.pecas, self.pedidos, self.raio = nome, larguras, [], [], [], 0

    def _forma(self, tipo, x, y, props):
        n = len(self.formas) + 1
        ident = f"shape:mv2-{n:03d}"
        self.formas.append({"x": x, "y": y, "rotation": 0, "isLocked": False, "opacity": 1, "meta": {}, "id": ident, "type": tipo,
                            "parentId": QUADRO, "index": "b" + DIGITOS[n // 62] + DIGITOS[n % 62], "typeName": "shape", "props": props})
        return ident

    def texto(self, xy, s, estilo, largura=None):
        cor, tam, escala = estilo
        return self._forma("text", *xy, {"color": cor, "size": tam, "w": largura / escala if largura else 8, "font": "draw",
                                          "textAlign": "start", "autoSize": largura is None, "scale": escala, "richText": rico(s)})

    def caixa(self, ret, rotulo, estilo):
        x, y, w, h = ret
        cor, recheio, tam, escala = estilo
        return self._forma("geo", x, y, {"w": w, "h": h, "geo": "rectangle", "dash": "draw", "growY": 0, "url": "", "scale": escala,
                                         "flipX": False, "flipY": False, "color": cor, "labelColor": "black", "fill": recheio, "size": tam,
                                         "font": "draw", "align": "middle", "verticalAlign": "middle", "richText": rico(rotulo)})

    def redonda(self, ret, rotulo, estilo):
        (x, y, w, h), (cor, recheio, tam, escala) = ret, estilo
        px = ROTULO_PX[tam] * escala
        borda = self._forma("draw", x, y, {"color": cor, "fill": recheio, "dash": "solid", "size": "s", "isComplete": True, "isClosed": True,
                                           "isPen": False, "scale": round(escala * 7 / 6, 3), "scaleX": 1, "scaleY": 1,
                                           "segments": [{"type": "free", "path": contorno(w, h, self.raio * h), "dim": 2}]})
        self.formas[-1]["meta"] = {"w": w, "h": h, "raio": self.raio}
        onde = (x + (w - self.largura(rotulo, px)) / 2, y + (h - px * 4 / 3) / 2)
        return [borda, self.texto(onde, rotulo, ("black", "m", px / TEXTO_PX["m"]))]

    def barra(self, x, y, altura, cor):
        return self._forma("arrow", x, y, {"kind": "arc", "elbowMidPoint": 0.5, "dash": "solid", "size": "xl", "fill": "none", "color": cor,
                                           "labelColor": "black", "bend": 0, "start": {"x": 0, "y": 0}, "end": {"x": 0, "y": altura},
                                           "arrowheadStart": "none", "arrowheadEnd": "none", "richText": rico(""),
                                           "labelPosition": 0.5, "font": "draw", "scale": 1})

    def largura(self, s, px):
        chave = f"{s}|{px:g}"
        self.pedidos.append({"chave": chave, "texto": s, "px": px})
        return self.larguras.get(chave, len(s) * px * 0.55)

    def tags(self, xy, limite, itens, estilo):
        (x, y), (cor, recheio, escala, alto) = xy, estilo
        px, saida, cx, cy = ROTULO_PX["m"] * escala, [], x, y
        feitor = self.redonda if self.raio else self.caixa
        for s in itens:
            w = round(self.largura(s, px) + 34 * escala)
            if cx > x and cx + w > x + limite:
                cx, cy = x, cy + alto + 12
            saida.append(feitor((cx, cy, w, alto), s, (cor, recheio, "m", escala)))
            cx += w + 14
        return saida, cy + alto

    def peca(self, nome, quando, efeito, ids):
        self.pecas.append({"nome": nome, "quando": quando, "efeito": efeito, "ids": [i for i in ids if i]})

    def documento(self):
        esquema = json.loads(ESQUEMA.read_text())
        quadro = {"x": 0, "y": 0, "rotation": 0, "isLocked": False, "opacity": 1, "meta": {}, "id": QUADRO, "type": "frame",
                  "props": {"w": 1920, "h": 1080, "name": self.nome, "color": "black"}, "parentId": "page:page", "index": "a1", "typeName": "shape"}
        fixos = [{"gridSize": 10, "name": "", "meta": {}, "id": "document:document", "typeName": "document"},
                 {"meta": {}, "id": "page:page", "name": "Page 1", "index": "a1", "typeName": "page"}]
        return {"tldrawFileFormatVersion": 1, "schema": esquema, "records": fixos + [quadro] + self.formas}


def entradas(m, k, grupos, efeitos):
    base, sub, tags = grupos
    m.peca(k, k, efeitos[0], base)
    m.peca(f"{k}-sub", f"{k}-sub", efeitos[1], [sub])
    for i, t in enumerate(tags):
        m.peca(f"{k}-tag-{i + 1}", f"{k}-tag-{i + 1}", efeitos[2], t if isinstance(t, list) else [t])


def coluna(m, y, com_barra):
    for p in PARTES:
        topo = y
        titulo = m.texto((250, y), p["titulo"], (p["cor"], "xl", 1.5))
        sub = m.texto((250, y + 92), p["sub"], ("grey", "l", 0.85), 1000)
        y += 92 + (41 if len(p["sub"]) < 60 else 83)
        tags, fim = m.tags((250, y + 14), 1000, p["tags"], (p["cor"], "solid", 1.2, 56)) if p["tags"] else ([], y)
        y = fim
        barra = m.barra(216, topo + 10, y - topo - 14, p["cor"]) if com_barra else None
        entradas(m, p["chave"], ([barra, titulo], sub, tags), ("sobe", "sobe", "pop"))
        y += 62
    return m


def variante_a(larguras):
    return coluna(Mapa("Cena 4 · variante A · mesma coluna, mais tinta", larguras), 64, True)


def variante_m(larguras):
    m = Mapa("Scene 4 · mixed pattern · today's map, bigger, one color per part, rounded tags", larguras)
    m.raio = RAIO
    return coluna(m, 90, False)


def variante_b(larguras):
    m = Mapa("Cena 4 · variante B · um cartão por parte", larguras)
    y = 26
    for p in PARTES:
        alto = 84 if not p["tags"] else 210
        titulo = m.texto((162, y), p["titulo"], (p["cor"], "xl", 1.4))
        cartao = m.caixa((150, y + 88, 1100, alto), "", (p["cor"], "solid", "l", 1.0))
        sub = m.texto((184, y + 108), p["sub"], ("black", "l", 0.9), 1030)
        tags, _ = m.tags((184, y + 108 + 88 + 14), 1030, p["tags"], (p["cor"], "semi", 1.25, 60)) if p["tags"] else ([], 0)
        entradas(m, p["chave"], ([titulo, cartao], sub, tags), ("sobe", "esq", "pop"))
        y += 88 + alto + 28
    return m


def variante_c(larguras):
    m = Mapa("Cena 4 · variante C · três colunas cheias de cor", larguras)
    linhas = {"agents": 1, "triggers": 5, "brakes": 3}
    for i, p in enumerate(PARTES):
        x = 100 + i * 570
        mais = m.texto((x - 56, 86), "+", ("grey", "xl", 1.5)) if i else None
        cabeca = m.caixa((x + 16, 70, 468, 120), p["titulo"], (p["cor"], "fill", "xl", 1.8))
        fila = 2 if p["chave"] == "triggers" else 3
        corpo_alto = 30 + linhas[p["chave"]] * 41 + (20 + fila * 70 if p["tags"] else 0) + 22
        corpo = m.caixa((x, 204, 500, corpo_alto), "", (p["cor"], "solid", "l", 1.0))
        sub = m.texto((x + 30, 222), p["sub"], ("black", "l", 0.84), 440)
        tags, _ = m.tags((x + 30, 222 + linhas[p["chave"]] * 41 + 22), 440, p["tags"], (p["cor"], "semi", 1.2, 58)) if p["tags"] else ([], 0)
        entradas(m, p["chave"], ([mais, cabeca, corpo], sub, tags), ("pop", "sobe", "pop"))
    return m


VARIANTES = {"a": variante_a, "b": variante_b, "c": variante_c}
RODADA_2 = {"m": variante_m}


def montar(letra):
    larguras = json.loads(LARGURAS.read_text()) if LARGURAS.exists() else {}
    return {**VARIANTES, **RODADA_2}[letra](larguras)


def pedidos():
    vistos = {}
    for letra in VARIANTES:
        for p in montar(letra).pedidos:
            vistos[p["chave"]] = p
    return list(vistos.values())
