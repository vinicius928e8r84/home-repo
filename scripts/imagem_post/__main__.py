import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from scripts.imagem_post import conferir, molde


def abrir(motor):
    return motor.chromium.launch(args=["--disable-lcd-text"])


def desenhar(navegador, dados):
    achados = conferir.dos_dados(dados)
    if achados:
        return None, achados
    aba = navegador.new_page(viewport={"width": conferir.LARGURA, "height": conferir.ALTURA})
    try:
        aba.set_content(molde.pagina(dados))
        aba.evaluate("document.fonts.ready")
        png = aba.screenshot()
        return png, conferir.da_pagina(aba.evaluate(conferir.MEDIR)) + conferir.da_imagem(png)
    finally:
        aba.close()


def main():
    leitor = argparse.ArgumentParser(description="Desenha a imagem do post e só grava a que passa nos checks.")
    leitor.add_argument("dados", type=Path, help='JSON: {"versao": {tipo, titulo, medida, rodape: {fonte, data, ressalva}, ...}}')
    leitor.add_argument("saida", type=Path)
    args = leitor.parse_args()
    reprovou = False
    with sync_playwright() as motor:
        navegador = abrir(motor)
        for versao, dados in json.loads(args.dados.read_text(encoding="utf-8")).items():
            png, achados = desenhar(navegador, dados)
            destino = args.saida / f"{args.dados.stem}-{versao}.png"
            if achados:
                reprovou = True
                print(f"{versao}: REPROVADA, nada gravado", *achados, sep="\n  - ")
            else:
                destino.write_bytes(png)
                print(f"{versao}: passou, {destino}")
        navegador.close()
    return int(reprovou)


if __name__ == "__main__":
    sys.exit(main())
