import json
import os

from scripts.video import voz_novas
from scripts.video.voz_texto import Achado

SEM_GRAVAR = 0
ABERTURA = (1, 1)
ABRE_FECHO = ("fecho", "closing")
IMAGENS = "img.json"
PASTA_DE_IMAGENS = "img"


def cheio(valor):
    return isinstance(valor, str) and bool(valor.strip())


def pontos(mapa):
    for cena in mapa:
        if cena.get("cena") != SEM_GRAVAR:
            for numero, ponto in enumerate(cena.get("pontos", []), 1):
                yield cena, f"c{cena['cena']}-p{numero}", ponto


def e_abertura_ou_fecho(cena, onde, ponto):
    titulo = str(ponto.get("titulo", "")).lower()
    return onde == f"c{ABERTURA[0]}-p{ABERTURA[1]}" or titulo.startswith(ABRE_FECHO)


def vista(ponto):
    ingles = ponto.get("en")
    if isinstance(ingles, dict):
        return {"ideia": ingles.get("idea"), "tela": ingles.get("screen"), "aponte": ingles.get("point"), "marque": ingles.get("mark")}
    return {campo: ponto.get(campo) for campo in ("ideia", "tela", "aponte", "marque")}


def completo(mapa):
    achados = []
    for cena, onde, ponto in pontos(mapa):
        if not cheio(vista(ponto)["ideia"]):
            achados.append(Achado(onde, "mapa-de-fala-completo", "falta a ideia do ponto"))
        precisa = ponto.get("precisa")
        if not isinstance(precisa, list) or not precisa or not all(isinstance(i, dict) and cheio(i.get("mostra")) for i in precisa):
            achados.append(Achado(onde, "mapa-de-fala-completo", "falta o que precisa aparecer (precisa, com 'mostra' em cada item)"))
        if "ponte" not in ponto or not (ponto["ponte"] is None or cheio(ponto["ponte"])):
            achados.append(Achado(onde, "mapa-de-fala-completo", "falta a ponte (texto da ponte, ou null quando o ponto não tem)"))
        if not isinstance(ponto.get("exata"), bool):
            achados.append(Achado(onde, "mapa-de-fala-completo", "falta 'exata' (true só na abertura e nos fechos)"))
        elif ponto["exata"] and not e_abertura_ou_fecho(cena, onde, ponto):
            achados.append(Achado(onde, "mapa-de-fala-completo", "frase exata fora da abertura e dos fechos: o ponto é só ideia, o que aparece e a ponte"))
    return achados


def chave_da_imagem(cena, ponto):
    ingles = ponto.get("en") if isinstance(ponto.get("en"), dict) else {}
    return ingles.get("img") or ponto.get("img") or cena.get("img_padrao")


def ler_imagens(pasta):
    caminho = os.path.join(pasta, IMAGENS)
    if not os.path.isfile(caminho):
        return None
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def defeito_da_imagem(cena, ponto, pasta, imagens):
    chave = chave_da_imagem(cena, ponto)
    if not chave:
        return "o ponto não aponta para uma imagem da tela (img no ponto ou img_padrao na cena)"
    if imagens is None or chave not in imagens:
        return f"a imagem '{chave}' não está em {IMAGENS}"
    arquivo = os.path.join(pasta, PASTA_DE_IMAGENS, imagens[chave][0])
    return None if os.path.isfile(arquivo) else f"a imagem '{chave}' não existe no disco: {arquivo}"


def com_tela(mapa, pasta):
    imagens = ler_imagens(pasta)
    achados = []
    for cena, onde, ponto in pontos(mapa):
        visto = vista(ponto)
        for campo in ("tela", "aponte", "marque"):
            if not cheio(visto[campo]):
                achados.append(Achado(onde, "ponto-com-tela-aponte-marque", f"falta {campo} (escreva 'livre' quando não há)" if campo != "tela" else "falta tela"))
        defeito = defeito_da_imagem(cena, ponto, pasta, imagens)
        if defeito:
            achados.append(Achado(onde, "ponto-com-tela-aponte-marque", defeito))
    return achados


def em_ingles(mapa):
    achados = []
    for cena in mapa:
        if cena.get("cena") == SEM_GRAVAR:
            continue
        onde = f"c{cena['cena']}"
        achados += voz_novas.ingles(onde, "o título da cena", cena.get("titulo"))
        achados += voz_novas.ingles(onde, "a tela da cena", (cena.get("en") or {}).get("tela", cena.get("tela")))
    for _cena, onde, ponto in pontos(mapa):
        for campo, texto in vista(ponto).items():
            achados += voz_novas.ingles(onde, f"{campo} do ponto", texto)
    return [Achado(a.onde, "mapa-em-ingles", a.detalhe) for a in achados]


def conferir(mapa, pasta):
    return completo(mapa) + com_tela(mapa, pasta) + em_ingles(mapa)
