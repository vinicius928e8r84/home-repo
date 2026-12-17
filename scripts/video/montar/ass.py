import numpy as np

from scripts.video.montar.base import dizer
from scripts.video.montar.legenda import blocos
from scripts.video.montar.legenda_largura import largura as largura_do_texto, largura_livre, margens
from scripts.video.montar.plano import plano
from scripts.video.montar.tempo import inicio_das_cenas
from scripts.video.montar.velocidade import saida

CABECALHO = """[Script Info]
ScriptType: v4.00+
PlayResX: {largura}
PlayResY: {altura}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{estilos}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ass_t(t):
    cs = max(0, int(round(t * 100)))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _estilos(P):
    lg, largura = P.pd.legenda, P.pd.quadro.largura
    meio = largura // 2
    centros = sorted({int(t.get("legenda_x", meio)) for t in P.telas.values()} | {meio})
    estilos = []
    for cx in centros:
        ml, mr = margens(P.pd, cx)
        estilos.append(f"Style: Fala{cx},{lg.fonte},{lg.tamanho},&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,0,0,1,{lg.contorno},{lg.sombra},2,"
                       f"{ml},{mr},{lg.margem_baixo},1")
    et = P.pd.etiqueta
    estilos.append(f"Style: Cena,{et.fonte},{et.tamanho},&H00FFFFFF,&H00FFFFFF,{et.cor},{et.cor},0,0,0,0,100,100,{et.espacamento},0,3,{et.contorno},0,9,"
                   f"{et.margem_lado},{et.margem_lado},{et.margem_baixo},1")
    return estilos


def _etiquetas(P, segs):
    et = P.pd.etiqueta
    ini = {c: saida(P, t) for c, t in inicio_das_cenas(segs).items()}
    base = int(P.cfg.get("etiqueta_base", 0))
    ev = []
    for n, c in enumerate(sorted(ini)):
        if (n == 0 and P.cfg.get("primeira_sem_etiqueta", False)) or P.cenas[c].get("sem_etiqueta"):
            continue
        ev.append(f"Dialogue: 1,{ass_t(ini[c] + et.entra_depois)},{ass_t(ini[c] + et.sai_depois)},Cena,,0,0,0,,"
                  f"{{\\fad({et.fade_entra},{et.fade_sai})}}{base + c:02d}  ·  {P.cenas[c]['nome'].upper()}")
    return ev


def _falas(P, bs):
    lg, meio = P.pd.legenda, P.pd.quadro.largura // 2
    ev = []
    for b in bs:
        cx = int(P.telas.get(b["tela"], {}).get("legenda_x", meio))
        ev.append(f"Dialogue: 0,{ass_t(b['ini'])},{ass_t(b['fim'])},Fala{cx},,0,0,0,,{{\\fad({lg.fade_entra},{lg.fade_sai})}}{b['texto']}")
    return ev


def legendas(P):
    segs, _ = plano(P)
    bs = blocos(P)
    q = P.pd.quadro
    cab = CABECALHO.format(largura=q.largura, altura=q.altura, estilos="\n".join(_estilos(P)))
    ev = _etiquetas(P, segs) + _falas(P, bs)
    P.trab.mkdir(parents=True, exist_ok=True)
    (P.trab / "legendas.ass").write_text(cab + "\n".join(ev) + "\n", encoding="utf-8")
    dur = [b["fim"] - b["ini"] for b in bs]
    maior = max(largura_do_texto(b["puro"], P.pd.legenda) for b in bs)
    fortes = sum(b["fortes"] for b in bs)
    mapa = f", {fortes} palavras fortes do mapa de prosodia em destaque" if fortes else ""
    dizer(f"legendas: {len(bs)} blocos, {np.mean(dur):.2f} s na tela em media (o menor {min(dur):.2f} s), ate {maior:.0f} px por linha (livre: {largura_livre(P.pd):.0f} px){mapa}")
