import math

from scripts.video.montar.legenda_largura import _medir
from scripts.video.montar.rodape import ass_t, faixa


def barra(altura, traco, semente, passo=16):
    ys = list(range(0, int(altura) + 1, passo)) + [int(altura)]
    esq = [(round(1.2 * math.sin(y / 23 + semente), 1), y) for y in ys]
    return "m " + " l ".join(f"{x} {y}" for x, y in esq + [(x + traco, y) for x, y in reversed(esq)])


def eventos(P, janela, texto):
    et = P.pd.etiqueta
    h = et.helium
    numero, titulo = texto
    wn = _medir(numero, et.arquivo_da_fonte, h.numero_tamanho)
    wt = _medir(titulo, et.arquivo_da_fonte, h.titulo_tamanho)
    barra_x = round(h.x + wn + h.vao_barra)
    texto_x = barra_x + h.vao_texto
    d = f"{ass_t(janela[0])},{ass_t(janela[1])}"
    fade = f"\\fad({h.fade_entra},{h.fade_sai})"
    base = f"{fade}\\bord0\\shad0"
    return [
        f"Dialogue: 2,{d},Rodape,,0,0,0,,{{\\an7\\pos({h.x},{h.y}){base}\\fn{et.fonte}\\fs{h.numero_tamanho}\\1c{h.cor_numero}&}}{numero}",
        f"Dialogue: 1,{d},Rodape,,0,0,0,,{{\\an7\\pos({barra_x},{h.y + 18}){base}\\1c{h.cor_numero}&\\p1}}{barra(80, h.barra_traco, 2.3)}",
        f"Dialogue: 2,{d},Rodape,,0,0,0,,{{\\an7\\pos({texto_x},{h.y + 12}){base}\\fn{h.fonte_chapeu}\\fs{h.chapeu_tamanho}\\1c{h.cor_chapeu}&\\1a{h.alfa_chapeu}}}{h.chapeu}",
        f"Dialogue: 2,{d},Rodape,,0,0,0,,{{\\an7\\pos({texto_x},{h.y + 36}){base}\\fn{et.fonte}\\fs{h.titulo_tamanho}\\1c{h.cor_titulo}&}}{titulo}",
        f"Dialogue: 1,{d},Rodape,,0,0,0,,{{\\an7\\pos({texto_x},{h.y + 108}){base}\\1c{h.cor_chapeu}&\\1a{h.alfa_regua}\\p1}}{faixa(round(wt), h.regua_traco, 1.7)}",
    ]
