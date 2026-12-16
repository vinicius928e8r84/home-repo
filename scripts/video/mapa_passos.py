import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
MODELO = os.path.join(AQUI, "mapa_passos.html")
PARTE_2 = os.path.join(AQUI, "mapa_passos_parte2.json")
USO = """python -m scripts.video.mapa_passos MAPA.png [--config mapa_passos_parte2.json] [--saida mapa-passos.html]

Lê o PNG exportado do mapa do tldraw (os quadros lado a lado) e escreve uma página
HTML sozinha, sem servidor: abre com duplo clique no navegador do PC. Cada cena
enche a tela e as peças entram uma a uma, por tecla."""


def erros_da_config(config):
    erros = []
    quadro = config.get("quadro", {})
    largura, altura = quadro.get("largura", 0), quadro.get("altura", 0)
    numeros = [cena.get("cena") for cena in config.get("cenas", [])]
    if not config.get("cenas"):
        erros.append("a config não tem cenas")
    if len(set(numeros)) != len(numeros):
        erros.append("há cena repetida na config")
    for cena in config.get("cenas", []):
        erros.extend(erros_da_cena(cena, largura, altura))
    return erros


def erros_da_cena(cena, largura, altura):
    rotulo = f"cena {cena.get('cena')}"
    pecas = cena.get("pecas", [])
    erros = [] if pecas else [f"{rotulo}: sem peças"]
    for peca in pecas:
        caixas = peca.get("caixas", [])
        if not peca.get("nome") or not caixas:
            erros.append(f"{rotulo}: peça sem nome ou sem caixa")
        for caixa in caixas:
            if not caixa_cabe(caixa, largura, altura):
                erros.append(f"{rotulo}, peça {peca.get('nome')}: caixa {caixa} fora do quadro {largura}x{altura}")
    return erros


def caixa_cabe(caixa, largura, altura):
    if len(caixa) != 4 or not all(isinstance(n, int) for n in caixa):
        return False
    x, y, w, h = caixa
    return x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= largura and y + h <= altura


def comando_recorte(mapa, config, numero, destino):
    quadro = config["quadro"]
    x = quadro["x0"] + quadro["passo"] * (numero - 1)
    fundo = config["fundo"].lstrip("#")
    filtro = (
        f"crop={quadro['largura']}:{quadro['altura']}:{x}:{quadro['y0']},"
        f"drawbox=x=0:y=0:w=iw:h=ih:color=0x{fundo}:t=2"
    )
    return ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", mapa, "-vf", filtro, "-frames:v", "1", destino]


def recortar(mapa, config, pasta, rodar=subprocess.run):
    imagens = {}
    for cena in config["cenas"]:
        destino = os.path.join(pasta, f"quadro-{cena['quadro']}.png")
        rodar(comando_recorte(mapa, config, cena["quadro"], destino), check=True)
        with open(destino, "rb") as arquivo:
            imagens[cena["cena"]] = "data:image/png;base64," + base64.b64encode(arquivo.read()).decode("ascii")
    return imagens


def montar_dados(config, imagens):
    cenas = [
        {"cena": c["cena"], "nome": c["nome"], "imagem": imagens[c["cena"]], "pecas": c["pecas"]}
        for c in config["cenas"]
    ]
    quadro = config["quadro"]
    return {"largura": quadro["largura"], "altura": quadro["altura"], "cenas": cenas}


def montar_pagina(config, imagens):
    with open(MODELO, encoding="utf-8") as arquivo:
        pagina = arquivo.read()
    dados = json.dumps(montar_dados(config, imagens), ensure_ascii=False).replace("</", "<\\/")
    trocas = {
        "__FUNDO__": config["fundo"],
        "__LARGURA__": str(config["quadro"]["largura"]),
        "__ALTURA__": str(config["quadro"]["altura"]),
        "__DADOS__": dados,
    }
    for marca, valor in trocas.items():
        pagina = pagina.replace(marca, valor)
    return pagina


def gerar(mapa, config, saida, rodar=subprocess.run):
    with tempfile.TemporaryDirectory() as pasta:
        imagens = recortar(mapa, config, pasta, rodar)
    with open(saida, "w", encoding="utf-8") as arquivo:
        arquivo.write(montar_pagina(config, imagens))
    return saida


def construir_parser():
    parser = argparse.ArgumentParser(prog="python -m scripts.video.mapa_passos", usage=USO, description=USO)
    parser.add_argument("mapa", help="PNG exportado do tldraw, com os quadros lado a lado")
    parser.add_argument("--config", default=PARTE_2, help="quadros, cores e peças de cada cena")
    parser.add_argument("--saida", default="mapa-passos.html")
    return parser


def avisar(texto):
    sys.stderr.write(texto + "\n")
    return 2


def main(argv=None):
    args = construir_parser().parse_args(argv)
    with open(args.config, encoding="utf-8") as arquivo:
        config = json.load(arquivo)
    erros = erros_da_config(config)
    for erro in erros:
        avisar(f"config reprovada: {erro}")
    if erros:
        return 2
    if not os.path.isfile(args.mapa):
        return avisar(f"o PNG do mapa não existe: {args.mapa}")
    try:
        sys.stdout.write(gerar(args.mapa, config, args.saida) + "\n")
    except FileNotFoundError:
        return avisar("o ffmpeg não está no PATH: ele recorta cada quadro do PNG")
    except subprocess.CalledProcessError as erro:
        return avisar(f"o ffmpeg recusou o recorte: {erro}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
