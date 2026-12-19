import os

from PIL import Image, ImageDraw

CELULA = (256, 144)
COLUNAS = 5
FAIXA_DO_TEXTO = 34
FUNDO = (24, 24, 28)


def formatar_views(valor):
    if valor is None:
        return "?"
    if valor >= 1_000_000:
        return f"{valor / 1_000_000:.1f}M"
    if valor >= 1000:
        return f"{valor / 1000:.0f}k"
    return str(valor)


def carregar_celula(caminho):
    try:
        imagem = Image.open(caminho).convert("RGB")
    except (OSError, ValueError, AttributeError, TypeError):
        return Image.new("RGB", CELULA, (60, 60, 60))
    return imagem.resize(CELULA)


def montar(itens, destino, colunas=COLUNAS):
    linhas = (len(itens) + colunas - 1) // colunas
    largura, altura = CELULA[0], CELULA[1] + FAIXA_DO_TEXTO
    folha = Image.new("RGB", (colunas * largura, linhas * altura), FUNDO)
    desenho = ImageDraw.Draw(folha)
    for i, (caminho, rotulo) in enumerate(itens):
        x, y = (i % colunas) * largura, (i // colunas) * altura
        folha.paste(carregar_celula(caminho), (x, y))
        desenho.text((x + 4, y + CELULA[1] + 4), rotulo[0], fill=(255, 255, 255))
        desenho.text((x + 4, y + CELULA[1] + 18), rotulo[1], fill=(170, 200, 255))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    folha.save(destino, quality=72)
    return destino


def rotulos_de_miniaturas(videos):
    return [(f"{v['relativo']:.1f}x  {formatar_views(v['views'])} views", v["titulo"][:42]) for v in videos]


def folha_de_miniaturas(videos, pasta_miniaturas, destino):
    itens = [(os.path.join(pasta_miniaturas, v["id"] + ".jpg"), r) for v, r in zip(videos, rotulos_de_miniaturas(videos))]
    return montar(itens, destino)


def folha_de_amostras(resultados, pasta, destino):
    itens = []
    for r in resultados:
        caminhos = [os.path.join(pasta, c) for c in r.get("quadros") or []][:3]
        caminhos += [None] * (3 - len(caminhos))
        rotulo = (f"{r.get('papel', '')}  {formatar_views(r.get('views'))} views", (r.get("titulo") or "")[:42])
        itens += [(c, rotulo if i == 0 else ("", "")) for i, c in enumerate(caminhos)]
    if not itens:
        return None
    return montar(itens, destino, colunas=3)
