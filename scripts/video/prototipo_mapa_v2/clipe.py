import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

VIDEO = "/home/factory/edicao-padrao/parte-1-v3.mp4"
L, A, FPS = 1920, 1080, 30
FUNDO = (11, 11, 11)
ANTES = (57.60, 59.42)
MAPA = (129.50, 140.3333)
FUSAO = 7
DEPOIS = 142.55
SOBRA = (141.90, (655, 725, 1090, 1443))
HORAS = {"brakes": 129.63, "brakes-sub": 130.70, "brakes-tag-1": 133.47, "brakes-tag-2": 134.03, "brakes-tag-3": 135.20,
         "brakes-tag-4": 136.60, "brakes-tag-5": 137.60, "brakes-tag-6": 138.63}
DURA = {"sobe": 0.42, "esq": 0.42, "pop": 0.32, "some": 0.38}


def suave(p):
    p = min(max(p, 0.0), 1.0)
    return 1 - (1 - p) ** 3


def volta(p):
    p = min(max(p, 0.0), 1.0)
    c = 1.70158
    return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2


def entrada(efeito, p):
    if efeito == "sobe":
        return 0.0, 28 * (1 - suave(p)), suave(p * 1.4), 1.0
    if efeito == "esq":
        return -56 * (1 - suave(p)), 0.0, suave(p * 1.4), 1.0
    if efeito == "pop":
        return 0.0, 0.0, suave(p * 2.5), 0.6 + 0.4 * volta(p)
    return 0.0, 0.0, suave(p), 1.0


def quadros(de, ate):
    cmd = ["ffmpeg", "-v", "error", "-threads", "2", "-ss", f"{de:.4f}", "-t", f"{ate - de:.4f}", "-i", VIDEO, "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    while True:
        b = p.stdout.read(L * A * 3)
        if len(b) < L * A * 3:
            break
        yield np.frombuffer(b, np.uint8).reshape(A, L, 3)
    p.wait()


def mascara_do_dono():
    m = np.zeros((A, L), bool)
    m[660:, 1445:] = True
    m[760:, 1400:] = True
    m[990:, 1270:] = True
    m[935:1025, 500:1230] = True
    return m


class Variante:
    def __init__(self, pasta, movimento):
        self.pecas = []
        for p in json.loads((pasta / "pecas.json").read_text()):
            img = Image.open(pasta / p["arquivo"]).convert("RGBA")
            caixa = img.getbbox()
            efeito = p["efeito"] if movimento else "some"
            self.pecas.append({"nome": p["nome"], "img": img.crop(caixa), "xy": caixa[:2], "t": HORAS.get(p["quando"], -9.0), "efeito": efeito})
        self.base = Image.new("RGBA", (L, A), FUNDO + (255,))
        self.postas = set()

    def quadro(self, t):
        for p in self.pecas:
            if p["nome"] not in self.postas and t >= p["t"] + DURA[p["efeito"]]:
                self.base.alpha_composite(p["img"], p["xy"])
                self.postas.add(p["nome"])
        q = self.base.copy()
        for p in self.pecas:
            if p["nome"] in self.postas or t < p["t"]:
                continue
            dx, dy, alfa, escala = entrada(p["efeito"], (t - p["t"]) / DURA[p["efeito"]])
            img, (x, y) = p["img"], p["xy"]
            if escala != 1.0:
                w, h = img.size
                nw, nh = max(1, round(w * escala)), max(1, round(h * escala))
                img, x, y = img.resize((nw, nh), Image.LANCZOS), x + (w - nw) / 2, y + (h - nh) / 2
            if alfa < 1.0:
                img = img.copy()
                img.putalpha(img.getchannel("A").point([int(v * alfa) for v in range(256)]))
            q.alpha_composite(img, (max(0, round(x + dx)), max(0, round(y + dy))))
        return np.asarray(q.convert("RGB"))


def sem_sobra(q, t):
    if t >= SOBRA[0]:
        return q
    a, b, c, d = SOBRA[1]
    q = q.copy()
    q[a:b, c:d] = FUNDO
    return q


def render(pasta, movimento, destino):
    v, dono = Variante(pasta, movimento) if pasta.name != "atual" else None, mascara_do_dono()
    mudo = destino.with_suffix(".mudo.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-threads", "2", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{A}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-threads", "2", str(mudo)]
    sai = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for q in quadros(*ANTES):
        sai.stdin.write(q.tobytes())
    n_mapa = round((MAPA[1] - MAPA[0]) * FPS)
    espera, ultimo = [], None
    for i, q in enumerate(quadros(MAPA[0], DEPOIS)):
        if v is None:
            sai.stdin.write(q.tobytes())
            continue
        if i >= n_mapa:
            q = sem_sobra(q, MAPA[0] + i / FPS)
        if i < n_mapa:
            ultimo = v.quadro(MAPA[0] + i / FPS)
            sai.stdin.write(np.where(dono[..., None], q, ultimo).tobytes())
        elif i < n_mapa + FUSAO:
            espera.append(q)
        else:
            for k, e in enumerate(espera):
                a = (k + 1) / (FUSAO + 1)
                mistura = (ultimo.astype(np.float32) * (1 - a) + q.astype(np.float32) * a).astype(np.uint8)
                sai.stdin.write(np.where(dono[..., None], e, mistura).tobytes())
            espera = []
            sai.stdin.write(q.tobytes())
    sai.stdin.close()
    sai.wait()
    som = (f"[0:a]atrim={ANTES[0]}:{ANTES[1]},asetpts=PTS-STARTPTS,afade=t=out:st={ANTES[1] - ANTES[0] - 0.03}:d=0.03[a];"
           f"[0:a]atrim={MAPA[0]}:{DEPOIS},asetpts=PTS-STARTPTS,afade=t=in:d=0.03[b];[a][b]concat=n=2:v=0:a=1[s]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-threads", "2", "-i", VIDEO, "-i", str(mudo), "-filter_complex", som, "-map", "1:v", "-map", "[s]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(destino)], check=True)
    mudo.unlink()


if __name__ == "__main__":
    render(Path(sys.argv[1]), sys.argv[2] == "movimento", Path(sys.argv[3]))
