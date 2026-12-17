import numpy as np
from scipy import ndimage

from scripts.video import regras
from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.conferir.fundo import PASSO, sobreposicao


def candidatos(s, fundo):
    lim = LIMITES["fantasma"]
    zona = s[: lim["zona_altura"] // PASSO]
    mascara = (zona >= fundo + lim["acima_do_fundo"]) & (zona <= lim["nivel_maximo"])
    mascara[lim["dono_y"] // PASSO:, lim["dono_x"] // PASSO:] = False
    fechada = ndimage.binary_closing(mascara, np.ones(tuple(lim["fecha"]), bool), border_value=0)
    rot, n = ndimage.label(fechada, structure=np.ones((3, 3), bool))
    achados = []
    for i, sl in enumerate(ndimage.find_objects(rot), 1):
        comp = rot[sl] == i
        area = int(comp.sum())
        alto, largo = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if area * PASSO**2 < lim["area_px"] or largo * PASSO > lim["largura_maxima"] or alto * PASSO > lim["altura_maxima"]:
            continue
        valores = zona[sl][comp & mascara[sl]]
        if len(valores):
            achados.append({"caixa": [sl[1].start * PASSO, sl[0].start * PASSO, sl[1].stop * PASSO, sl[0].stop * PASSO], "area": area, "nivel": int(np.percentile(valores, 90))})
    return achados


def subiu(s, pendente):
    lim = LIMITES["fantasma"]
    x0, y0, x1, y1 = [v // PASSO for v in pendente["caixa"]]
    return int((s[y0:y1, x0:x1] >= pendente["nivel"] + lim["sobe_niveis"]).sum()) >= lim["sobe_fracao"] * pendente["area"]


class Fantasmas:
    def __init__(self, taxa):
        self.taxa = taxa
        self.abertas, self.pendentes, self.achados = [], [], []

    def longo(self, o):
        return (o["fim"] - o["ini"] + 1) / self.taxa >= LIMITES["fantasma"]["dura_s"] - 1e-9

    def revelar(self, k, s, fundo, vistos):
        lim = LIMITES["fantasma"]
        presentes = [o for o in self.abertas if any(sobreposicao(o["ultima"], c["caixa"]) >= lim["sobreposicao"] for c in vistos)]
        esperando = self.pendentes + [o for o in self.abertas if o not in presentes and self.longo(o)]
        for p in esperando:
            if k - p["fim"] > lim["janela_s"] * self.taxa:
                self.pendentes = [o for o in self.pendentes if o is not p]
            elif subiu(s, p):
                self.pendentes = [o for o in self.pendentes if o is not p]
                self.abertas = [o for o in self.abertas if o is not p]
                self.achados.append({"t0": p["ini"] / self.taxa, "t1": (p["fim"] + 1) / self.taxa, "revelado": k / self.taxa, "caixa": p["caixa"], "nivel": p["nivel"], "fundo": fundo})

    def quadro(self, k, s, fundo):
        lim = LIMITES["fantasma"]
        vistos = candidatos(s, fundo)
        self.revelar(k, s, fundo, vistos)
        for c in vistos:
            alvo = next((o for o in self.abertas if sobreposicao(o["ultima"], c["caixa"]) >= lim["sobreposicao"]), None)
            if alvo is None:
                alvo = {"ini": k, **c}
                self.abertas.append(alvo)
            alvo.update(fim=k, ultima=c["caixa"], caixa=c["caixa"], area=c["area"], nivel=c["nivel"])
        velhas = [o for o in self.abertas if k - o["fim"] > lim["lacuna_quadros"]]
        self.abertas = [o for o in self.abertas if o not in velhas]
        self.pendentes += [o for o in velhas if self.longo(o)]

    def fim(self):
        return self.achados


def descrever(a):
    x0, y0, x1, y1 = a["caixa"]
    return f"{mmss(a['t0'])}–{mmss(a['t1'])}: área apagada no nível {a['nivel']} ({x1 - x0}×{y1 - y0} px em ({x0}, {y0})), e em {mmss(a['revelado'])} sobe a mais de {LIMITES['fantasma']['sobe_niveis']} níveis: era um item ainda não revelado"


TRAVA = "revelacao-sem-fantasma"


def experimental():
    return regras.experimental(TRAVA)


def conferir_fantasma(c, varredura):
    nome = f"{TRAVA}: o que não entrou não aparece"
    if not varredura["de_mapa"]:
        c.rel.sem_medida("revelacao", nome, "nenhum quadro de mapa no vídeo")
        return
    registrar = c.rel.trava_experimental if experimental() else c.rel.trava
    registrar("revelacao", nome, [descrever(a) for a in varredura["fantasmas"]], f"nenhum item apagado que depois clareia em {varredura['de_mapa']} quadros de mapa")
