import base64
import json
import math
import struct
import sys
from pathlib import Path

from scripts import pessoal

AQUI = Path(__file__).resolve().parent
PAGINA = "page:mapa"
DIGITOS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
USO = "python -m scripts.video.mapa.desenho CENA.json SAIDA.tldr"
MAPAS_DA_SERIE = "videos/serie/mapas"
LARGURAS_DA_SERIE = "videos/serie/larguras.json"


def ler(nome):
    return json.loads((AQUI / nome).read_text(encoding="utf-8"))


def estilo():
    return ler("estilo.json")


def mapas_da_serie():
    return pessoal.caminho(MAPAS_DA_SERIE, Path.is_dir)


def larguras_medidas():
    medidas, serie = ler("larguras.json"), pessoal.pasta() / LARGURAS_DA_SERIE
    if serie.is_file():
        privadas = json.loads(serie.read_text(encoding="utf-8"))
        for chave in ("larguras", "linhas"):
            medidas[chave] = {**medidas.get(chave, {}), **privadas.get(chave, {})}
    return medidas


def rico(texto):
    return {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": texto}]} if texto else {"type": "paragraph"}]}


def pontos_do_contorno(w, h, r):
    pontos = [(r, 0.0)]
    for cx, cy, a0 in ((w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)):
        pontos += [(cx + r * math.cos(math.radians(a0 + g)), cy + r * math.sin(math.radians(a0 + g))) for g in range(0, 91, 9)]
    pontos.append((r, 0.0))
    denso = [pontos[0]]
    for a, b in zip(pontos, pontos[1:]):
        k = max(1, round(math.dist(a, b) / 3))
        denso += [(a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k) for i in range(1, k + 1)]
    return denso


def contorno(w, h, r):
    denso = pontos_do_contorno(w, h, r)
    passos = [struct.pack("<ee", b[0] - a[0], b[1] - a[1]) for a, b in zip(denso, denso[1:])]
    return base64.b64encode(struct.pack("<ff", *denso[0]) + b"".join(passos)).decode()


class Desenho:
    def __init__(self, estilo_do_mapa, larguras):
        self.e, self.larguras, self.formas, self.sem_medida = estilo_do_mapa, larguras, [], []

    def forma(self, tipo, xy, props, meta):
        n = len(self.formas) + 1
        self.formas.append({"x": xy[0], "y": xy[1], "rotation": 0, "isLocked": False, "opacity": 1, "meta": meta, "id": f"shape:mapa-{n:03d}",
                            "type": tipo, "parentId": PAGINA, "index": "b" + DIGITOS[n // 62] + DIGITOS[n % 62], "typeName": "shape", "props": props})

    def largura(self, texto, px):
        medida = self.larguras["larguras"].get(texto)
        if medida is None:
            self.sem_medida.append(texto)
            return len(texto) * px * self.e["largura_estimada"]
        return medida * px / self.larguras["letra_px"]

    def texto(self, xy, texto, traje, meta):
        cor, tamanho, escala, largura = traje
        px = self.e["letra_px"][tamanho] * escala
        linhas = 1 if largura is None else max(1, math.ceil(len(texto) / self.e["subtitulo"]["letras_por_linha"]))
        medida = self.larguras.get("linhas", {}).get(texto)
        larga = round(medida * px / self.larguras["letra_px"]) if medida else largura or round(len(texto) * px * self.e["largura_estimada"])
        caixa = [larga, round(px * 4 / 3 * linhas)]
        self.forma("text", xy, {"color": cor, "size": tamanho, "w": largura / escala if largura else 8, "font": self.e["fonte"], "textAlign": "start",
                                "autoSize": largura is None, "scale": escala, "richText": rico(texto)}, {**meta, "caixa": caixa})

    def etiqueta(self, ret, rotulo, meta):
        x, y, w, h = ret
        t, cor = self.e["etiqueta"], meta["cor"]
        px = self.e["rotulo_px"][t["tamanho"]] * t["escala"]
        borda = {"color": cor, "fill": t["recheio"], "dash": "solid", "size": "s", "isComplete": True, "isClosed": True, "isPen": False,
                 "scale": round(t["escala"] * 7 / 6, 3), "scaleX": 1, "scaleY": 1,
                 "segments": [{"type": "free", "path": contorno(w, h, t["raio"] * h), "dim": 2}]}
        base = {"parte": meta["parte"], "passo": meta["passo"]}
        self.forma("draw", (x, y), borda, {**base, "papel": "etiqueta", "caixa": [w, h]})
        onde = (x + (w - self.largura(rotulo, px)) / 2, y + (h - px * 4 / 3) / 2)
        self.texto(onde, rotulo, (t["letra"], "m", px / self.e["letra_px"]["m"], None), {**base, "papel": "rotulo"})
        self.formas[-1]["meta"]["caixa"] = [round(self.largura(rotulo, px)), round(px * 4 / 3)]

    def etiquetas(self, xy, itens, meta):
        t, limite = self.e["etiqueta"], self.e["coluna"]["largura"]
        px = self.e["rotulo_px"][t["tamanho"]] * t["escala"]
        cx, cy = xy
        for i, rotulo in enumerate(itens):
            w = round(self.largura(rotulo, px) + t["folga"] * t["escala"])
            if cx > xy[0] and cx + w > xy[0] + limite:
                cx, cy = xy[0], cy + t["altura"] + t["entre_linhas"]
            self.etiqueta((cx, cy, w, t["altura"]), rotulo, {**meta, "passo": meta["passo"] + i})
            cx += w + t["vao"]
        return cy + t["altura"]

    def parte(self, parte, y, passo):
        e = self.e
        x, sub, etiquetas = e["coluna"]["x"], e["subtitulo"], parte.get("etiquetas") or []
        base = {"parte": parte["chave"]}
        self.texto((x, y), parte["titulo"], (parte["cor"], e["titulo"]["tamanho"], e["titulo"]["escala"], None), {**base, "papel": "titulo", "passo": passo})
        self.texto((x, y + e["titulo"]["altura"]), parte["sub"], (sub["cor"], sub["tamanho"], sub["escala"], e["coluna"]["largura"]),
                   {**base, "papel": "sub", "passo": passo + 1})
        linhas = max(1, math.ceil(len(parte["sub"]) / sub["letras_por_linha"]))
        y += e["titulo"]["altura"] + sub["linha"] * linhas - 1
        if etiquetas:
            y = self.etiquetas((x, y + e["etiqueta"]["acima"]), etiquetas, {**base, "cor": parte["cor"], "passo": passo + 2})
        return y + e["coluna"]["entre_partes"], passo + 2 + len(etiquetas)

    def ancoras(self):
        q = self.e["quadro"]
        lado = self.e["ancora"]["lado"]
        cantos = ((0, 0), (q["largura"] - lado, 0), (0, q["altura"] - lado), (q["largura"] - lado, q["altura"] - lado))
        return [{"x": x, "y": y, "rotation": 0, "isLocked": False, "opacity": 0, "meta": {"papel": "ancora"}, "id": f"shape:ancora-{n}",
                 "type": "geo", "parentId": PAGINA, "index": f"a{n + 1}", "typeName": "shape",
                 "props": {"geo": "rectangle", "w": lado, "h": lado, "color": "black", "fill": "none", "dash": "solid", "size": "s", "font": self.e["fonte"],
                           "align": "middle", "verticalAlign": "middle", "growY": 0, "url": "", "scale": 1, "flipX": False, "flipY": False, "labelColor": "black",
                           "richText": rico("")}} for n, (x, y) in enumerate(cantos, 1)]

    def documento(self, nome):
        fixos = [{"gridSize": 10, "name": "", "meta": {}, "id": "document:document", "typeName": "document"},
                 {"meta": {}, "id": PAGINA, "name": nome, "index": "a1", "typeName": "page"}]
        return {"tldrawFileFormatVersion": 1, "schema": ler("esquema.json"), "records": fixos + self.ancoras() + self.formas}


def css_da_tela(estilo_do_mapa=None):
    cor = "rgb({}, {}, {})".format(*(estilo_do_mapa or estilo())["fundo"]["rgb"])
    return (f"html, body {{ background: {cor}; }}\n"
            f".tl-container, .tl-container.tl-theme__dark, .tl-theme__dark {{ --tl-color-background: {cor}; }}\n"
            f".tl-background {{ background-color: {cor}; }}\n")


def desenhar(cena, estilo_do_mapa=None, larguras=None):
    d = Desenho(estilo_do_mapa or estilo(), larguras or larguras_medidas())
    y, passo = cena.get("y", d.e["coluna"]["y"]), 1
    for parte in cena["partes"]:
        y, passo = d.parte(parte, y, passo)
    return d.documento(cena["nome"]), sorted(set(d.sem_medida))


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        sys.stderr.write(f"uso: {USO}\n")
        return 2
    documento, sem_medida = desenhar(json.loads(Path(args[0]).read_text(encoding="utf-8")))
    Path(args[1]).write_text(json.dumps(documento, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(args[1]).with_suffix(".css").write_text(css_da_tela(), encoding="utf-8")
    for rotulo in sem_medida:
        sys.stderr.write(f"aviso: largura de '{rotulo}' estimada; rode scripts.video.mapa.fotos para medir\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
