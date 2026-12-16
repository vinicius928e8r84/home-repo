from collections import Counter
from statistics import median

from scripts.video import prosodia_medidas as medidas
from scripts.video import roteiro
from scripts.video.limiares import LIMIARES
from scripts.video.prosodia_alinhar import casar

CORES = ("verde", "amarela", "vermelha")
SEM_MAPA = "sem mapa de prosódia: passe --prosodia roteiro/prosodia.json, o mapa aprovado da parte"
SEM_FRASE = "nenhuma frase do mapa de prosódia foi achada na fala"
FAIXA = LIMIARES["faixa_de_tom"]
PAUSAS_COR = LIMIARES["pausas_na_cor"]
RITMO = LIMIARES["ritmo"]
COR = LIMIARES["cor"]


def nota_de_forte(forte):
    razao = forte["ok"] / forte["de"]
    return 0 if razao == 1 else 1 if razao >= COR["forte_amarela_a_partir_de"] else 2


def nota_de_faixa(faixa):
    return 0 if faixa >= FAIXA["verde_st"] else 1 if faixa >= FAIXA["amarela_st"] else 2


def nota_de_pausas(pausas):
    pct = 100 * pausas["no_lugar"] / pausas["n"]
    return 0 if pct >= PAUSAS_COR["verde_pct"] else 1 if pct >= PAUSAS_COR["amarela_pct"] else 2


def nota_de_contorno(contorno):
    if contorno["dito"] == contorno["esperado"]:
        return 0
    return 1 if contorno["dito"] == "plano" else 2


def nota_de_ritmo(ppm):
    if RITMO["verde_ppm"][0] <= ppm <= RITMO["verde_ppm"][1]:
        return 0
    return 1 if RITMO["amarelo_ppm"][0] <= ppm <= RITMO["amarelo_ppm"][1] else 2


NOTAS = {
    "forte": nota_de_forte, "tom_faixa_st": nota_de_faixa, "pausas": nota_de_pausas,
    "contorno": nota_de_contorno, "ppm": nota_de_ritmo,
}


def notas_por_medida(frase):
    return {campo: NOTAS[campo](frase[campo]) for campo in NOTAS if frase[campo] is not None}


def cor_da_frase(frase):
    pontos = list(notas_por_medida(frase).values())
    if not pontos:
        return None, None
    total = sum(pontos)
    return total, CORES[0 if total <= COR["verde_ate_pontos"] else 1 if total <= COR["amarela_ate_pontos"] else 2]


def medidas_da_frase(casada, entrada, formas):
    medicoes = {
        "forte": medidas.fortes(casada, formas, entrada.get("forte") or []),
        "pausas": medidas.pausas(casada, entrada.get("blocos") or [], len(formas)),
        "contorno": medidas.contorno(casada, entrada.get("entonacao")),
        "tom_faixa_st": medidas.faixa_de_tom(casada),
        "ppm": medidas.ritmo(casada),
    }
    return {c: v for c, (v, _) in medicoes.items()}, {c: m for c, (_, m) in medicoes.items() if m}


def avaliar_frase(palavras, entrada):
    texto = entrada.get("frase")
    formas = roteiro.formas_do_texto(texto) if isinstance(texto, str) else []
    casada = casar(formas, palavras) if formas else None
    if casada is None:
        return None
    valores, notas = medidas_da_frase(casada, entrada, formas)
    pontos, cor = cor_da_frase(valores)
    inicio, fim = round(casada.palavras[0]["inicio"], 3), round(casada.palavras[-1]["fim"], 3)
    return {
        "frase": texto, "inicio": inicio, "fim": fim, "achado": casada.achado, **valores,
        "notas": notas, "pontos": pontos, "pontos_por_medida": notas_por_medida(valores), "cor": cor,
    }


def avaliar(palavras, mapa):
    achadas = (avaliar_frase(palavras, e) for e in mapa if isinstance(e, dict))
    return [f for f in achadas if f is not None]


def razao_pct(partes, total):
    return round(100 * partes / total) if total else None


def agregar_forte(frases):
    fortes = [f["forte"] for f in frases if f["forte"]]
    return razao_pct(sum(f["ok"] for f in fortes), sum(f["de"] for f in fortes))


def agregar_pausas(frases):
    pausas = [f["pausas"] for f in frases if f["pausas"]]
    return razao_pct(sum(p["no_lugar"] for p in pausas), sum(p["n"] for p in pausas))


def agregar_contorno(frases):
    medidos = [f["contorno"] for f in frases if f["contorno"]]
    return razao_pct(sum(1 for c in medidos if c["dito"] == c["esperado"]), len(medidos))


def agregar_faixa(frases):
    faixas = [f["tom_faixa_st"] for f in frases if f["tom_faixa_st"] is not None]
    return round(median(faixas), 1) if faixas else None


def motivo_do_campo(frases, campo):
    motivos = Counter(f["notas"][campo] for f in frases if campo in f["notas"])
    return motivos.most_common(1)[0][0] if motivos else "nenhuma frase do mapa teve a medida"


def agregar(frases):
    cores = Counter(f["cor"] for f in frases if f["cor"])
    valores = {
        "enfase_pct": agregar_forte(frases), "pausas_no_lugar_pct": agregar_pausas(frases),
        "contorno_pct": agregar_contorno(frases), "tom_faixa_st": agregar_faixa(frases),
        "prosodia": {cor: cores[cor] for cor in CORES} if cores else None,
    }
    campo_da_nota = {"enfase_pct": "forte", "pausas_no_lugar_pct": "pausas", "contorno_pct": "contorno"}
    return {
        c: (v, None if v is not None else SEM_FRASE if not frases else motivo_do_campo(frases, campo_da_nota.get(c, c)))
        for c, v in valores.items()
    }
