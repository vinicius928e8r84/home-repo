import json
import subprocess

from PIL import Image, ImageChops

from scripts.video.montar import chave_relativa, desenho, motion
from scripts.video.montar.base import FF, caminho_de
from scripts.video.montar.fundo import imagem_no_fundo
from scripts.video.montar.geo import geo_do

SAIDA = 0.2


class Leitor:
    def __init__(self, P, d, desde):
        self.w, self.h = d["largura"], d["altura"]
        vel, fps = float(d.get("velocidade", 1.0)), P.pd.quadro.fps
        ss = float(d.get("inicio", 0.0)) + max(0.0, desde) * vel
        x0, y0, x1, y1 = d.get("corte") or (0, 0, 0, 0)
        corte = f"crop={x1 - x0}:{y1 - y0}:{x0}:{y0}," if d.get("corte") else ""
        filtro = f"{corte}setpts=PTS/{vel},fps={fps},scale={self.w}:{self.h}:flags=lanczos"
        cmd = FF + ["-threads", str(P.pd.codificacao.fios), "-ss", f"{ss:.4f}", "-i", str(caminho_de(P.raiz, d["arquivo"])), "-an", "-vf", filtro,
                    "-f", "rawvideo", "-pix_fmt", "rgba" if d.get("alfa") else "rgb24", "-"]
        self.canais = 4 if d.get("alfa") else 3
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        self.masc, self.borda = motion.molde((self.w, self.h), d.get("raio", 18), d.get("borda", "roxo"), d.get("traco", 4))
        self.atual, self.n = None, 0

    def proximo(self):
        dados = self.proc.stdout.read(self.w * self.h * self.canais)
        if len(dados) == self.w * self.h * self.canais:
            img = Image.frombytes("RGBA" if self.canais == 4 else "RGB", (self.w, self.h), dados).convert("RGBA")
            masc = ImageChops.multiply(img.getchannel("A"), self.masc)
            img.alpha_composite(self.borda)
            img.putalpha(masc)
            self.atual, self.n = img, self.n + 1
        return self.atual

    def fechar(self):
        self.proc.stdout.close()
        self.proc.kill()
        self.proc.wait()


def estado_de(e, t):
    if t < e["t"] or (e["fim"] is not None and t >= e["fim"] + SAIDA):
        return None
    p = min(1.0, (t - e["t"]) / max(1e-6, e["dur"]))
    sai = 1.0 if e["fim"] is None or t < e["fim"] else max(0.0, 1.0 - (t - e["fim"]) / SAIDA)
    return (round(p, 3), round(motion.pulso(t, e["pulsos"]), 4), round(motion.nivel(t, e["niveis"]) * sai, 3))


def _colar(quadro, img, x, y):
    x, y = int(round(x)), int(round(y))
    cx, cy = max(0, -x), max(0, -y)
    w, h = min(img.width, quadro.width - x), min(img.height, quadro.height - y)
    if w - cx <= 0 or h - cy <= 0:
        return
    quadro.alpha_composite(img.crop((cx, cy, w, h)), (x + cx, y + cy))


class Pintor:
    def __init__(self, P, p):
        self.P, self.p, self.q = P, p, P.pd.quadro
        self.ms = [P.motions[i] for i in p["mot"]]
        t = P.trechos[p["k"]]
        self.g = (geo_do(P, t) if P.telas[P.trechos[p["k"]]["tela"]].get("zoom") == "dono" else None) or {"dono": None, "zoom_ok": False, "dx": 0, "dy": 0}
        self.imgs, self.leitores, self.paineis = {}, {}, {}
        self.ultimo, self.bytes = (None, (None, None)), (None, None)
        self.vazio = Image.new("RGBA", (self.q.largura, self.q.altura), (0, 0, 0, 0))

    def _painel(self, mi, m):
        if mi not in self.paineis:
            tam = (self.q.largura, self.q.altura)
            im = Image.new("RGBA", tam, tuple(m["fundo"]) + (255,))
            if m.get("imagem"):
                mp = self.P.pd.mapa
                imagem = desenho.imagem_de({"tipo": "imagem", **m["imagem"]}, self.P.raiz).resize(tam)
                im.alpha_composite(imagem_no_fundo(imagem, m["fundo"], mp.folga_do_fundo))
            self.paineis[mi] = im
        return self.paineis[mi]

    def _quanto(self, m, t):
        f = m["fundido"]
        return 1.0 if f <= 0 else round(max(0.0, min(1.0, (t - m["a"]) / f, (m["b"] - t) / f)), 3)

    def _fundido(self, painel, m, t):
        q = self._quanto(m, t)
        if q >= 0.999:
            return painel
        im = painel.copy()
        im.putalpha(painel.getchannel("A").point(lambda v: int(v * q)))
        return im

    def _img(self, chave, e, t):
        d = e["d"]
        if d.get("tipo") == "video":
            if chave not in self.leitores:
                self.leitores[chave] = Leitor(self.P, d, t - e["t"])
            return self.leitores[chave].proximo()
        if chave not in self.imgs:
            self.imgs[chave] = desenho.imagem_de(d, self.P.raiz)
        return self.imgs[chave]

    def _por(self, quadro, peca, img, st):
        m, e = peca
        p, pul, niv = st
        img, dx, dy, alfa, esc = motion.entrada(img, e["efeito"], p)
        w0, h0 = img.size
        esc, alfa = esc * pul, alfa * niv
        if abs(esc - 1.0) > 1e-3:
            img = img.resize((max(1, round(w0 * esc)), max(1, round(h0 * esc))), Image.LANCZOS)
        if alfa < 0.999:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(lambda v: int(v * max(0.0, alfa))))
        x, y = e["x"] + dx - (img.width - w0) / 2, e["y"] + dy - (img.height - h0) / 2
        if e["centro"]:
            x, y = x - w0 / 2, y - h0 / 2
        if m["ancora"] == "mapa":
            x, y = x + self.g["dx"], y + self.g["dy"]
        _colar(quadro, img, x, y)

    def _estado(self, t):
        ativos, estado = [], []
        for mi, m in enumerate(self.ms):
            if not m["a"] - 1e-6 <= t < m["b"] - 1e-6:
                continue
            ativos.append((mi, m))
            estado.append(("painel", mi, self._quanto(m, t)) if m["painel"] else ())
            for e in m["els"]:
                st = estado_de(e, t)
                estado.append(st if e["d"].get("tipo") != "video" or st is None else st + (t,))
        return ativos, estado

    def _pintar_um(self, quadro, ativo, estados, t):
        mi, m = ativo
        if m["painel"]:
            quadro.alpha_composite(self._fundido(self._painel(mi, m), m, t))
        for ei, (e, st) in enumerate(zip(m["els"], estados)):
            if st is None:
                continue
            img = self._img((mi, ei), e, t)
            if img is not None:
                self._por(quadro, (m, e), img, st[:3])

    def _corte(self, ativos):
        if not self.g["dono"]:
            return 0
        return max([i + 1 for i, (_, m) in enumerate(ativos) if m["painel"] == "dono"], default=0)

    def camadas(self, t):
        ativos, estado = self._estado(t)
        if estado == self.ultimo[0]:
            return self.ultimo[1]
        corte, k, feitas = self._corte(ativos), 0, []
        for parte in (ativos[:corte], ativos[corte:]):
            quadro = Image.new("RGBA", (self.q.largura, self.q.altura), (0, 0, 0, 0)) if parte else None
            for mi, m in parte:
                n = len(m["els"])
                self._pintar_um(quadro, (mi, m), estado[k + 1:k + 1 + n], t)
                k += 1 + n
            feitas.append(quadro)
        self.ultimo = (estado, tuple(feitas))
        return self.ultimo[1]

    def quadro(self, t):
        camadas = self.camadas(t)
        if camadas is not self.bytes[0]:
            self.bytes = (camadas, (camadas[1] or self.vazio).tobytes())
        return self.bytes[1]

    def fechar(self):
        for leitor in self.leitores.values():
            leitor.fechar()


def chave_do_motion(P, p):
    return json.dumps([[chave_relativa.janela(P.motions[i], p["t"]) for i in p["mot"]], p["n"], p["zoom"]], sort_keys=True)


def gravar_motion(P, p, cmd):
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    pintor, fps = Pintor(P, p), P.pd.quadro.fps
    try:
        for i in range(p["n"]):
            proc.stdin.write(pintor.quadro(p["t"] + i / fps))
        proc.stdin.close()
    except BrokenPipeError:
        pass
    finally:
        pintor.fechar()
    return proc.wait() == 0
