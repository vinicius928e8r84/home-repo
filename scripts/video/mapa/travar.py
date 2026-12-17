import argparse
import sys

from scripts.video import regras
from scripts.video.mapa import desenho, formas, travas_desenho, travas_fala

USO = "python -m scripts.video.mapa.travar MAPA.tldr [--falas CENA.json] [--quadro QUADRO.png [--passo N]]"
NAO_RODOU = (OSError, ValueError, KeyError, ImportError)


def escondidas(documento, estilo, passo):
    return [(formas.nome(forma), formas.caixa(forma, estilo)) for forma in formas.pecas(documento)
            if passo is not None and forma.get("meta", {}).get("passo", 0) > passo]


def do_quadro(caminho, documento, estilo, passo):
    import numpy as np
    from PIL import Image

    from scripts.video.mapa import travas_quadro

    if len([pagina for pagina in formas.quadros(documento) if formas.pecas(documento, pagina)]) != 1:
        raise ValueError("para conferir o quadro, o arquivo .tldr precisa ter uma página só com peças")
    with Image.open(caminho) as imagem:
        pixels = np.asarray(imagem.convert("RGB"))
    return travas_quadro.conferir(pixels, estilo, escondidas(documento, estilo, passo))


def conferir(args, estilo):
    documento = formas.ler(args.mapa)
    achados = travas_desenho.conferir(documento, estilo)
    if args.falas:
        achados += [f"peca-do-mapa-tem-fala: {achado}" for achado in travas_fala.peca_tem_fala(documento, formas.ler(args.falas)["falas"])]
    if args.quadro:
        achados += do_quadro(args.quadro, documento, estilo, args.passo)
    return achados


def separar(achados):
    experimentais = {}
    firmes, a_prova = [], []
    for achado in achados:
        trava = achado.split(":")[0]
        if trava not in experimentais:
            experimentais[trava] = regras.experimental(trava)
        (a_prova if experimentais[trava] else firmes).append(achado)
    return firmes, a_prova


def construir_parser():
    parser = argparse.ArgumentParser(prog=USO.split(" MAPA")[0], description="Confere um mapa do tldraw contra o padrão de scripts/video/mapa/estilo.json")
    parser.add_argument("mapa", help="o arquivo .tldr da cena")
    parser.add_argument("--falas", help="um JSON com a lista \"falas\" da cena, na ordem em que são ditas")
    parser.add_argument("--quadro", help="o quadro da cena em PNG, 1920x1080, só o mapa (sem a câmera e sem a legenda)")
    parser.add_argument("--passo", type=int, help="o último passo já revelado no PNG; sem ele, o PNG é o mapa inteiro")
    return parser


def main(argv=None, saida=None):
    saida = saida or sys.stdout
    args = construir_parser().parse_args(argv)
    try:
        achados = conferir(args, desenho.estilo())
    except NAO_RODOU as erro:
        saida.write(f"não rodou: {erro}\n")
        return 2
    firmes, a_prova = separar(achados)
    for achado in firmes:
        saida.write(f"reprovado: {achado}\n")
    for achado in a_prova:
        saida.write(f"experimental: reprovaria: {achado}\n")
    if not firmes:
        saida.write(f"aprovado: {args.mapa} segue o padrão do mapa\n")
    return 1 if firmes else 0


if __name__ == "__main__":
    sys.exit(main())
