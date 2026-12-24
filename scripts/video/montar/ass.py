import numpy as np

from scripts.video.montar.base import dizer
from scripts.video.montar.caneta import partes
from scripts.video.montar.legenda import blocos
from scripts.video.montar.legenda_largura import largura as largura_do_texto, largura_livre, margens
from scripts.video.montar.plano import plano
from scripts.video.montar.rodape import ass_t, etiquetas
from scripts.video.montar.tempo import inicio_das_cenas
from scripts.video.montar.tropecos import avisos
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


def _estilos(P):
    lg, largura = P.pd.legenda, P.pd.quadro.largura
    meio = largura // 2
    centros = sorted({int(t.get("legenda_x", meio)) for t in P.telas.values()} | {meio})
    estilos = []
    for cx in centros:
        ml, mr = margens(P.pd, cx)
        estilos.append(f"Style: Fala{cx},{lg.fonte},{lg.tamanho},{lg.cor_cantada},{lg.cor_a_cantar},{lg.cor_contorno},{lg.cor_sombra},0,0,0,0,100,100,0,0,1,{lg.contorno},{lg.sombra},2,"
                       f"{ml},{mr},{lg.margem_baixo},1")
    et = P.pd.etiqueta
    estilos.append(f"Style: Rodape,{et.fonte},{et.titulo_tamanho},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,1,0,0,0,1")
    if lg.modo == "palavra":
        estilos.append(f"Style: Sublinhado,{lg.fonte},{lg.tamanho},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1")
    return estilos


def _falas(P, bs):
    lg, meio = P.pd.legenda, P.pd.quadro.largura // 2
    ev = []
    for b in bs:
        cx = int(P.telas.get(b["tela"], {}).get("legenda_x", meio))
        if lg.modo == "caneta":
            ev += [f"Dialogue: 0,{ass_t(a)},{ass_t(z)},Fala{cx},,0,0,0,,{t}" for a, z, t in partes(lg, b)]
            continue
        if lg.modo == "palavra":
            from scripts.video.montar import palavra
            ev += palavra.eventos(P, b, cx)
            continue
        ev.append(f"Dialogue: 0,{ass_t(b['ini'])},{ass_t(b['fim'])},Fala{cx},,0,0,0,,{{\\fad({lg.fade_entra},{lg.fade_sai})}}{b['texto']}")
    return ev


def legendas(P):
    segs, _ = plano(P)
    bs = blocos(P)
    q = P.pd.quadro
    cab = CABECALHO.format(largura=q.largura, altura=q.altura, estilos="\n".join(_estilos(P)))
    ev = etiquetas(P, inicio_das_cenas(segs), saida) + _falas(P, bs)
    P.trab.mkdir(parents=True, exist_ok=True)
    (P.trab / "legendas.ass").write_text(cab + "\n".join(ev) + "\n", encoding="utf-8")
    for aviso in avisos(bs):
        dizer(aviso)
    dur = [b["fim"] - b["ini"] for b in bs]
    maior = max(largura_do_texto(b["puro"], P.pd.legenda) for b in bs)
    fortes = sum(b["fortes"] for b in bs)
    mapa = f", {fortes} palavras fortes do mapa de prosodia em destaque" if fortes else ""
    dizer(f"legendas: {len(bs)} blocos, {np.mean(dur):.2f} s na tela em media (o menor {min(dur):.2f} s), ate {maior:.0f} px por linha (livre: {largura_livre(P.pd):.0f} px){mapa}")
