import math

from scripts.video.montar.legenda_largura import _medir, margens
from scripts.video.montar.rodape import ass_t

COR_AMARE = "&H0019C4FC&"
COR_CONTORNO = "&H000C0C0C&"
FADE_SAI = 120
SOBE_MS = 130
RISCO_ATRASO = 0.09
RISCO_MS = 250


def _risco(largura, semente, espessura=4.5, passo=12):
    n = max(2, int(math.ceil(largura / passo)))
    xs = [largura * i / n for i in range(n + 1)]
    cima = [(round(x, 1), round(1.8 * math.sin(x * 0.045 + semente), 1)) for x in xs]
    baixo = [(x, round(y + espessura, 1)) for x, y in reversed(cima)]
    return "m " + " l ".join(f"{x} {y}" for x, y in cima + baixo)


def eventos(P, b, cx):
    lg, q = P.pd.legenda, P.pd.quadro
    ml, mr = margens(P.pd, cx)
    livre = q.largura - ml - mr
    sp = _medir(" ", lg.arquivo_da_fonte, lg.tamanho)
    ms = b["marcas"]
    larguras = [_medir(w, lg.arquivo_da_fonte, lg.tamanho) for _, w, _ in ms]
    tot = sum(larguras) + sp * (len(ms) - 1)
    x = ml + (livre - tot) / 2
    y = q.altura - lg.margem_baixo
    falas, riscos = [], []
    fim = ass_t(b["fim"])
    for i, ((t, w, forte), ww) in enumerate(zip(ms, larguras)):
        tw = max(b["ini"], min(b["fim"] - 0.02, t - 0.04)) if i else b["ini"]
        xi = round(x)
        x += ww + sp
        cor = lg.cor_forte + "&" if forte else lg.cor_cantada + "&"
        falas.append(
            f"Dialogue: 1,{ass_t(tw)},{fim},Fala{cx},,0,0,0,,"
            f"{{\\an1\\move({xi},{y + 9},{xi},{y},0,{SOBE_MS})\\alpha&HFF&\\t(0,{SOBE_MS},\\alpha&H00&)"
            f"\\fad(0,{FADE_SAI})\\bord3\\3c{COR_CONTORNO}\\shad0\\1c{cor}}}{w}"
        )
        if forte and tw + RISCO_ATRASO < b["fim"]:
            lw = max(8, round(_medir(w.strip(","), lg.arquivo_da_fonte, lg.tamanho)))
            ly = y + 6
            tr = ass_t(tw + RISCO_ATRASO)
            c0 = f"\\clip({xi - 2},{ly - 10},{xi - 2},{ly + 14})"
            c1 = f"\\clip({xi - 2},{ly - 10},{xi + lw + 6},{ly + 14})"
            riscos.append(
                f"Dialogue: 0,{tr},{fim},Sublinhado,,0,0,0,,"
                f"{{\\an7\\pos({xi},{ly}){c0}\\t(0,{RISCO_MS},{c1})\\fad(0,{FADE_SAI})"
                f"\\bord0\\shad0\\1c{COR_AMARE}\\p1}}{_risco(lw, len(w))}"
            )
    return falas + riscos
