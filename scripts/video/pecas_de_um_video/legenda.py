import re
from types import SimpleNamespace

from scripts.video.montar import padrao
from scripts.video.montar.ass import CABECALHO
from scripts.video.montar.base import norm
from scripts.video.montar.legenda import partir
from scripts.video.montar.legenda_largura import largura
from scripts.video.montar.rodape import ass_t
from scripts.video.montar.texto import fim_de_frase

LARGURA, ALTURA = 1080, 1920
AREA_SEGURA = {"x": (120, 940), "y": (250, 1500)}
TAMANHO = 104
LARGURA_DA_LINHA = 760
BASE_DA_LEGENDA = 1420
CENTRO = 530


def estilo():
    pd = padrao.carregar()
    pd.legenda = SimpleNamespace(**{**vars(pd.legenda), "tamanho": TAMANHO, "largura_max": LARGURA_DA_LINHA, "contorno": 7, "sombra": 4})
    return pd


def _falas(palavras, vao):
    falas, atual = [], []
    for i, p in enumerate(palavras):
        atual.append({"w": p["palavra"], "t": p["inicio"], "e": p["fim"]})
        if i + 1 == len(palavras) or fim_de_frase(p["palavra"]) or palavras[i + 1]["inicio"] - p["fim"] > vao:
            falas.append(atual)
            atual = []
    return falas


def blocos(palavras, pd):
    return [b for fala in _falas(palavras, pd.legenda.vao) for b in partir(fala, lambda _: LARGURA_DA_LINHA, pd)]


def _forte(palavra, destaques, lg):
    limpa = norm(palavra)
    return bool(re.search(r"\d", palavra)) or limpa in lg.numeros[1:] or limpa in destaques


def _linha(bloco, destaques, lg):
    partes = []
    for k, w in enumerate(bloco):
        ate = bloco[k + 1]["t"] if k + 1 < len(bloco) else w["e"]
        marca = "{\\k" + str(max(1, round((ate - w["t"]) * 100))) + "}"
        cor = ("{\\1c" + lg.cor_forte + "&}", "{\\1c" + lg.cor_cantada + "&}") if _forte(w["w"], destaques, lg) else ("", "")
        partes.append(marca + cor[0] + w["w"].replace("{", "(").replace("}", ")") + cor[1])
    return " ".join(partes)


def montar(palavras, inicio, fim, destaques=()):
    pd = estilo()
    lg, bs = pd.legenda, blocos(palavras, pd)
    fortes = {norm(p) for d in destaques for p in d.split()}
    eventos = []
    for k, b in enumerate(bs):
        proximo = bs[k + 1][0]["t"] if k + 1 < len(bs) else fim
        sai = min(proximo, b[-1]["e"] + lg.resto, fim)
        eventos.append(f"Dialogue: 0,{ass_t(b[0]['t'] - inicio)},{ass_t(sai - inicio)},Fala,,0,0,0,,{{\\pos({CENTRO},{BASE_DA_LEGENDA})}}{_linha(b, fortes, lg)}")
    estilo_ass = (f"Style: Fala,{lg.fonte},{lg.tamanho},{lg.cor_cantada},{lg.cor_a_cantar},{lg.cor_contorno},{lg.cor_sombra},"
                  f"0,0,0,0,100,100,0,0,1,{lg.contorno},{lg.sombra},2,0,0,0,1")
    maior = max(largura(" ".join(w["w"] for w in b), lg) for b in bs)
    return CABECALHO.format(largura=LARGURA, altura=ALTURA, estilos=estilo_ass) + "\n".join(eventos) + "\n", maior
