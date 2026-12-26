import io
import re
from datetime import datetime

import numpy as np
from PIL import Image

LARGURA, ALTURA = 1080, 1350
LINHAS_DO_TITULO = 2
LETRA, LETRA_DO_RODAPE = 28, 26
BORDA = 24
BRANCO = 0xFFFFFF
COR_VIVA, CLARA = 90, 60
FOLGA_DO_TOM = 12
PONTOS_SOLTOS = 300
DATA = re.compile(r"[A-Z][a-z]{2} \d{1,2} \d{4}$")

MEDIR = """() => {
  const titulo = new Set()
  const textos = [], andar = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  while (andar.nextNode()) {
    const no = andar.currentNode, pai = no.parentElement
    if (!no.textContent.trim() || pai.closest('style, script')) continue
    const faixa = document.createRange(); faixa.selectNodeContents(no)
    if (pai.closest('h1')) [...faixa.getClientRects()].forEach(r => titulo.add(Math.round(r.bottom)))
    const r = faixa.getBoundingClientRect(), caixa = pai.getBoundingClientRect()
    textos.push({
      texto: no.textContent.trim(), px: parseFloat(getComputedStyle(pai).fontSize), rodape: !!pai.closest('.rodape'),
      fora: r.left < 0 || r.top < 0 || r.right > innerWidth || r.bottom > innerHeight || r.right > caixa.right + 1,
    })
  }
  return {linhas_do_titulo: titulo.size, textos}
}"""


def _data_existe(escrita):
    achada = DATA.search(escrita)
    try:
        return bool(achada and datetime.strptime(achada[0], "%b %d %Y"))
    except ValueError:
        return False


def dos_dados(dados):
    achados = []
    if not dados.get("medida", "").strip():
        achados.append("falta o subtítulo com a medida")
    rodape = dados.get("rodape") or {}
    achados += [f"falta no rodapé: {campo}" for campo in ("fonte", "data", "ressalva") if not rodape.get(campo, "").strip()]
    if rodape.get("data", "").strip() and not _data_existe(rodape["data"]):
        achados.append(f"a data do rodapé precisa terminar como Dec 24 2026: {rodape['data']}")
    return achados


def da_pagina(medida):
    achados = []
    if medida["linhas_do_titulo"] > LINHAS_DO_TITULO:
        achados.append(f"título com {medida['linhas_do_titulo']} linhas, o máximo é {LINHAS_DO_TITULO}")
    for texto in medida["textos"]:
        minimo = LETRA_DO_RODAPE if texto["rodape"] else LETRA
        if texto["px"] < minimo:
            achados.append(f"letra de {texto['px']:g} px, o mínimo é {minimo}: {texto['texto']}")
        if texto["fora"]:
            achados.append(f"texto passa da área dele: {texto['texto']}")
    return achados


def _fundo(pontos):
    moldura = np.ones(pontos.shape[:2], bool)
    moldura[BORDA:-BORDA, BORDA:-BORDA] = False
    cores, vezes = np.unique(pontos.astype(int) @ [65536, 256, 1], return_counts=True)
    if (pontos[moldura] != 255).any() or cores[vezes.argmax()] != BRANCO:
        return ["o fundo não é branco puro"]
    return []


def _destaque(imagem):
    tom, cor, brilho = np.moveaxis(np.asarray(imagem.convert("HSV")).astype(int), 2, 0)
    tons = np.bincount(tom[(cor > COR_VIVA) & (brilho > CLARA)], minlength=256)
    if tons.sum() < PONTOS_SOLTOS:
        return ["falta a cor de destaque"]
    distancia = np.abs(np.arange(256) - tons.argmax())
    outros = tons[np.minimum(distancia, 256 - distancia) > FOLGA_DO_TOM].sum()
    return ["há mais de uma cor de destaque"] if outros > PONTOS_SOLTOS else []


def da_imagem(png):
    imagem = Image.open(io.BytesIO(png)).convert("RGB")
    if imagem.size != (LARGURA, ALTURA):
        return [f"a imagem tem {imagem.width}x{imagem.height}, precisa ter {LARGURA}x{ALTURA}"]
    return _fundo(np.asarray(imagem)) + _destaque(imagem)
