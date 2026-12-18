import json
import sys
from pathlib import Path

from scripts.video.mapa import desenho

CENAS = desenho.AQUI / "cenas"
TRACO = "l"
NEUTRA = "grey"
ESCADA = 0.15
USO = "python -m scripts.video.mapa.cena CENA.json SAIDA.tldr"


class Cena(desenho.Desenho):
    def __init__(self, dados, estilo_do_mapa=None, medidas=None):
        super().__init__(estilo_do_mapa or desenho.estilo(), medidas or desenho.ler("larguras.json"))
        self.dados, self.chave, self.nome, self.caixas, self.ultima = dados, dados["chave"], dados["nome"], {}, (0, 0, 0, 0)
        self.passos = []
        for passo in dados["passos"]:
            nomes = 0
            for p in passo.get("pecas", []):
                nomes += 1 if p.get("texto") else 0
                if not self.passos or p is passo["pecas"][0] or (p.get("texto") and nomes > 1):
                    self.passos.append({"na": passo["na"], "depois": round(passo.get("depois", 0.0) + ESCADA * max(0, nomes - 1), 3),
                                        "vez": passo.get("vez", 1), "ids": []})
                antes = len(self.formas)
                self.FEITORES[p["tipo"]](self, p, {"parte": p.get("parte", self.chave), "papel": p["tipo"], "passo": len(self.passos)})
                self.passos[-1]["ids"] += [f["id"] for f in self.formas[antes:]]

    def cor(self, nome, onde="cores"):
        if nome not in self.e[onde]:
            raise ValueError(f"{self.chave}: '{nome}' não está em {onde} do estilo do mapa")
        return nome

    def base(self, p):
        return self.caixas[p["ref"]] if "ref" in p else self.ultima

    def guardar(self, p, caixa):
        self.ultima = caixa
        if "id" in p:
            self.caixas[p["id"]] = caixa

    def lugar(self, p, w, h):
        x0, y0, x1, y1 = self.base(p)
        if "apos" in p:
            x, y = x1 + p["apos"], (y0 + y1 - h) / 2
        elif "abaixo" in p:
            x, y = x0, y1 + p["abaixo"]
        else:
            x, y = p["xy"]
        if p.get("centro"):
            x = (x0 + x1 - w) / 2
        x, y = round(x + p.get("dx", 0)), round(y + p.get("dy", 0))
        self.guardar(p, (x, y, x + w, y + h))
        return x, y

    def escrito(self, p, meta):
        e, tipo = self.e, p["tipo"]
        molde = e["subtitulo"] if tipo == "sub" else e["titulo"]
        escala = p.get("escala", 1.0 if tipo == "texto" else molde["escala"])
        px = e["letra_px"][molde["tamanho"]] * escala
        w, h = round(self.largura(p["texto"], px)), round(px * 4 / 3)
        cor = {"sub": lambda: e["subtitulo"]["cor"], "titulo": lambda: self.cor(p["cor"], "cores_de_parte"), "texto": lambda: self.cor(p.get("cor", "black"))}[tipo]()
        self.texto(self.lugar(p, w, h), p["texto"], (cor, molde["tamanho"], escala, None), meta)
        self.formas[-1]["meta"]["caixa"] = [w, h]

    def rotulada(self, p, meta):
        t = self.e["etiqueta"]
        px = self.e["rotulo_px"][t["tamanho"]] * t["escala"]
        w = p.get("w") or round(self.largura(p["texto"], px) + t["folga"] * t["escala"])
        h = t["altura"]
        x, y = self.lugar(p, w, h)
        self.etiqueta((x, y, w, h), p["texto"], {**meta, "cor": self.cor(p["cor"], "recheios")})

    def traco(self, p, meta):
        x0, y0, x1, y1 = self.base(p)
        if "de" in p:
            a, b = p["de"], p["para"]
        else:
            a = (x1 + p["apos"], (y0 + y1) / 2)
            b = (self.caixas[p["ate"]][0] - p["apos"] if "ate" in p else a[0] + p["comprimento"], a[1])
        props = {"kind": "arc", "elbowMidPoint": 0.5, "dash": "draw", "size": TRACO, "fill": "none", "color": self.cor(p.get("cor", NEUTRA)),
                 "labelColor": "black", "bend": 0, "start": {"x": 0, "y": 0}, "end": {"x": b[0] - a[0], "y": b[1] - a[1]}, "arrowheadStart": "none",
                 "arrowheadEnd": "arrow" if p["tipo"] == "seta" else "none", "richText": desenho.rico(""), "labelPosition": 0.5,
                 "font": self.e["fonte"], "scale": 1}
        self.forma("arrow", tuple(a), props, meta)
        self.guardar(p, (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))

    def figura(self, p, meta):
        recheio, (w, h) = p.get("recheio", "solid"), p["wh"]
        if recheio not in self.e["recheios_aceitos"]:
            raise ValueError(f"{self.chave}: recheio '{recheio}' fora do estilo do mapa")
        props = {"w": w, "h": h, "geo": p.get("forma", "rectangle"), "dash": "draw", "growY": 0, "url": "", "scale": p.get("escala", 1),
                 "flipX": False, "flipY": False, "color": self.cor(p.get("cor", NEUTRA)), "labelColor": "black", "fill": recheio,
                 "size": p.get("tamanho", TRACO), "font": self.e["fonte"], "align": "middle", "verticalAlign": "middle",
                 "richText": desenho.rico(p.get("texto", ""))}
        self.forma("geo", self.lugar(p, w, h), props, meta)

    FEITORES = {"titulo": escrito, "sub": escrito, "texto": escrito, "etiqueta": rotulada, "seta": traco, "linha": traco, "figura": figura}

    def textos(self):
        return sorted({f["props"]["richText"]["content"][0]["content"][0]["text"] for f in self.formas if f["type"] == "text"})


def ler(caminho, medidas=None):
    return Cena(json.loads(Path(caminho).read_text(encoding="utf-8")), None, medidas)


def chaves():
    return sorted(arquivo.stem for arquivo in CENAS.glob("*.json"))


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        sys.stderr.write(f"uso: {USO}\n")
        return 2
    cena = ler(args[0])
    Path(args[1]).write_text(json.dumps(cena.documento(cena.nome), ensure_ascii=False, indent=1), encoding="utf-8")
    Path(args[1]).with_suffix(".css").write_text(desenho.css_da_tela(), encoding="utf-8")
    for texto in sorted(set(cena.sem_medida)):
        sys.stderr.write(f"aviso: largura de '{texto}' estimada; rode scripts.video.mapa.fotos para medir no tldraw\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
