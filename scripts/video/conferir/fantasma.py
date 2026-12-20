from collections import deque

import numpy as np
from scripts.video.conferir import morfologia
from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.conferir.fundo import PASSO, sobreposicao


def candidatos(s, fundo):
    lim = LIMITES["fantasma"]
    zona = s[: lim["zona_altura"] // PASSO]
    mascara = (zona >= fundo + lim["acima_do_fundo"]) & (zona <= lim["nivel_maximo"])
    mascara[lim["dono_y"] // PASSO:, lim["dono_x"] // PASSO:] = False
    fechada = morfologia.fechar(mascara, lim["fecha"])
    rot, caixas = morfologia.objetos(fechada, morfologia.OITO)
    achados = []
    for i, sl in enumerate(caixas, 1):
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


def piscou(ant, atual, prox):
    lim = LIMITES["fantasma"]
    z = [np.asarray(q[: lim["zona_altura"] // PASSO]).astype(np.int16) for q in (ant, atual, prox)]
    estavel = np.abs(z[0] - z[2]) < lim["piscada_nivel"]
    sobe = (z[1] - np.maximum(z[0], z[2]) >= lim["piscada_nivel"]) & (z[1] <= lim["nivel_maximo"])
    desce = (np.minimum(z[0], z[2]) - z[1] >= lim["piscada_nivel"]) & (np.minimum(z[0], z[2]) <= lim["nivel_maximo"])
    return int(((sobe | desce) & estavel).sum()) * PASSO**2


def isoladas(pontos, taxa):
    lim = LIMITES["fantasma"]
    por = dict(pontos)
    perto, longe = round(lim["piscada_pico_s"] * taxa), round(lim["piscada_folga_s"] * taxa)
    achados = []
    for k, v in pontos:
        if v < lim["piscada_px"] or v < max(por.get(j, 0) for j in range(k - perto, k + perto + 1)):
            continue
        vizinhos = [por[j] for j in range(k - longe, k + longe + 1) if j in por and abs(j - k) > perto]
        mediana = float(np.median(vizinhos)) if vizinhos else 0.0
        if v >= lim["piscada_razao"] * max(mediana, 1.0):
            achados.append({"t": k / taxa, "px": v, "mediana": int(mediana)})
    return achados


def juntar_piscadas(achados):
    grupos = []
    for a in achados:
        if grupos and a["t"] - grupos[-1][-1]["t"] <= LIMITES["fantasma"]["piscada_junta_s"]:
            grupos[-1].append(a)
        else:
            grupos.append([a])
    return [{"t0": g[0]["t"], "t1": g[-1]["t"], "px": max(a["px"] for a in g), "mediana": min(a["mediana"] for a in g)} for g in grupos]


class Fantasmas:
    def __init__(self, taxa):
        self.taxa = taxa
        self.abertas, self.pendentes, self.achados = [], [], []
        self.ultimos, self.pontos = deque(maxlen=3), []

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

    def vizinhos(self, k, s):
        if self.ultimos and k - self.ultimos[-1][0] != 1:
            self.ultimos.clear()
        self.ultimos.append((k, s))
        if len(self.ultimos) == 3:
            self.pontos.append((self.ultimos[1][0], piscou(*(q for _, q in self.ultimos))))

    def piscadas(self):
        return juntar_piscadas(isoladas(self.pontos, self.taxa))

    def quadro(self, k, s, fundo, vistos=None):
        lim = LIMITES["fantasma"]
        self.vizinhos(k, s)
        vistos = candidatos(s, fundo) if vistos is None else vistos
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


def descrever_piscada(a):
    mesmo = f"em {mmss(a['t0'])}" if a["t1"] == a["t0"] else f"entre {mmss(a['t0'])} e {mmss(a['t1'])}"
    return f"{mesmo}: {a['px']} px do mapa piscam por um quadro (nos vizinhos, {a['mediana']} px): é uma tela antiga que aparece por um instante atrás do mapa"


def conferir_fantasma(c, varredura):
    nome = f"{TRAVA}: o que não entrou não aparece"
    if not varredura["de_mapa"]:
        c.rel.sem_medida("revelacao", nome, "nenhum quadro de mapa no vídeo")
        return
    c.rel.aviso("revelacao", nome, [descrever(a) for a in varredura["fantasmas"]], f"nenhum item apagado que depois clareia em {varredura['de_mapa']} quadros de mapa")
    c.rel.trava_experimental("revelacao", f"{TRAVA}: nenhum quadro de tela antiga pisca atrás do mapa", [descrever_piscada(a) for a in varredura.get("piscadas", [])], f"nenhum quadro piscando em {varredura['de_mapa']} quadros de mapa")
