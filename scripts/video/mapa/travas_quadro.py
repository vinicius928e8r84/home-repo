import numpy as np

LADOS = ("de cima", "de baixo", "esquerda", "direita")


def mascara(caixas, forma):
    dentro = np.zeros(forma, bool)
    for x0, y0, x1, y1 in caixas:
        dentro[y0:y1, x0:x1] = True
    return dentro


def livre(estilo, forma):
    return ~mascara(estilo["canto_da_camera"] + [estilo["legenda"]], forma)


def nivel(quadro, onde):
    return np.median(quadro[onde].reshape(-1, 3), 0)


def distancia(quadro, cor):
    return np.abs(quadro.astype(np.int16) - np.asarray(cor, np.int16)).max(2)


def tamanho(quadro, estilo):
    padrao = estilo["quadro"]
    if quadro.shape[:2] == (padrao["altura"], padrao["largura"]):
        return []
    return [f"quadro de {quadro.shape[1]} x {quadro.shape[0]}. Conserto: exporte o quadro em {padrao['largura']} x {padrao['altura']}"]


def fundo_do_motion(quadro, estilo):
    fundo = estilo["fundo"]
    medido = nivel(quadro, livre(estilo, quadro.shape[:2]))
    if np.abs(medido - np.asarray(fundo["rgb"])).max() <= fundo["tolerancia"]:
        return []
    return [f"fundo ({', '.join(str(int(c)) for c in medido)}). Conserto: o fundo do mapa é o do motion, ({', '.join(map(str, fundo['rgb']))}), "
            f"com folga de {fundo['tolerancia']}; pinte a tela do tldraw com desenho.css_da_tela"]


def faixas(forma, borda):
    alto, largo = forma
    return ((slice(0, borda), slice(0, largo)), (slice(alto - borda, alto), slice(0, largo)),
            (slice(0, alto), slice(0, borda)), (slice(0, alto), slice(largo - borda, largo)))


def borda_a_borda(quadro, estilo):
    fundo, forma, achados = estilo["fundo"], quadro.shape[:2], []
    aberto = livre(estilo, forma)
    outra_cor = distancia(quadro, nivel(quadro, aberto)) > fundo["tolerancia"]
    for lado, faixa in zip(LADOS, faixas(forma, fundo["borda_px"])):
        fora = float((outra_cor[faixa] & aberto[faixa]).sum()) / max(int(aberto[faixa].sum()), 1)
        if fora > fundo["borda_fora"]:
            achados.append(f"borda {lado}: {100 * fora:.1f}% com outra cor. Conserto: uma cor só de borda a borda; "
                           "sem frame no desenho, a tela do tldraw pintada com desenho.css_da_tela e nenhuma peça encostada na borda")
    return achados


def tinta(quadro, estilo):
    aberto = livre(estilo, quadro.shape[:2])
    return distancia(quadro, nivel(quadro, aberto)) > estilo["tinta"]["diferenca"]


def ocupacao(quadro, estilo):
    aberto = livre(estilo, quadro.shape[:2])
    ys, xs = np.where(tinta(quadro, estilo) & aberto)
    if not len(xs):
        return 0.0
    return float((xs.max() - xs.min() + 1) * (ys.max() - ys.min() + 1)) / float(aberto.sum())


def ocupacao_minima(quadro, estilo):
    medida, minimo = ocupacao(quadro, estilo), estilo["minimos"]["ocupacao"]
    if medida >= minimo:
        return []
    return [f"o mapa ocupa {100 * medida:.0f}% da área livre do quadro. Conserto: o mínimo é {100 * minimo:.0f}%; aumente e centre as peças"]


def canto_da_camera(quadro, estilo):
    forma = quadro.shape[:2]
    embaixo = tinta(quadro, estilo) & mascara(estilo["canto_da_camera"], forma) & ~mascara([estilo["marca_dagua_do_tldraw"]], forma)
    quantos = int(embaixo.sum())
    if quantos <= estilo["tinta"]["no_canto_px"]:
        return []
    ys, xs = np.where(embaixo)
    return [f"{quantos} px do mapa embaixo da câmera do rosto, a partir de ({int(xs.min())}, {int(ys.min())}). "
            "Conserto: tire a peça do canto de baixo à direita; a caixa do recorte do dono está em estilo.json"]


def fantasma(quadro, escondidas, estilo):
    achados, limite = [], estilo["minimos"]["fantasma"]
    diferenca = distancia(quadro, nivel(quadro, livre(estilo, quadro.shape[:2])))
    for nome, (x, y, w, h) in escondidas:
        visto = int((diferenca[max(round(y), 0):round(y + h), max(round(x), 0):round(x + w)] > limite).sum())
        if visto > estilo["tinta"]["fantasma_px"]:
            achados.append(f"{nome}: {visto} px aparecem antes do passo da peça. Conserto: a peça só entra no passo dela; nada apagado no lugar")
    return achados


TRAVAS = {
    "mapa-fundo-do-motion": fundo_do_motion,
    "fundo-de-borda-a-borda": borda_a_borda,
    "mapa-ocupacao-minima": ocupacao_minima,
    "canto-da-camera-livre": canto_da_camera,
}


def conferir(quadro, estilo, escondidas=()):
    errado = tamanho(quadro, estilo)
    if errado:
        return [f"quadro: {errado[0]}"]
    inteiro = {trava: exame for trava, exame in TRAVAS.items() if not escondidas or trava != "mapa-ocupacao-minima"}
    achados = [f"{trava}: {achado}" for trava, exame in inteiro.items() for achado in exame(quadro, estilo)]
    return achados + [f"mapa-sem-fantasma: {achado}" for achado in fantasma(quadro, escondidas, estilo)]
