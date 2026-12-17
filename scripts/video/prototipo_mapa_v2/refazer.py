import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

from scripts.video.prototipo_mapa_v2 import clipe, exportar, medir, pagina, variantes

AQUI = Path(__file__).resolve().parent
CLIPES = (("atual", False, "atual"), *((letra, movimento, f"variante-{letra}") for letra, movimento in medir.MOVIMENTO.items()))
QUADROS = (("atual", 12.40, "atual", None), ("variante-a", 12.40, "variante-a", None), ("variante-b", 12.40, "variante-b", None),
           ("variante-c", 12.40, "variante-c", None), ("atual", 14.60, "motion", None), ("atual", 13.32, "sobra", (960, 560, 1920, 1080)))


def empacotar(trabalho, saida):
    tld = trabalho / "tld"
    tld.mkdir(parents=True, exist_ok=True)
    for nome in ("package.json", "tldraw_pagina.jsx"):
        shutil.copy(AQUI / nome, tld / nome)
    if not (tld / "node_modules" / "tldraw").exists():
        subprocess.run(["npm", "install", "--no-audit", "--no-fund", "--loglevel=error"], cwd=tld, check=True)
    subprocess.run([str(tld / "node_modules" / ".bin" / "esbuild"), "tldraw_pagina.jsx", "--bundle", f"--outfile={saida / 'pagina.js'}", "--jsx=automatic",
                    '--define:process.env.NODE_ENV="production"', "--loader:.woff2=dataurl", "--loader:.svg=dataurl", "--log-level=warning"], cwd=tld, check=True)


def quadro(video, t, destino, corte):
    bruto = destino.with_suffix(".png")
    subprocess.run(["ffmpeg", "-v", "error", "-threads", "2", "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", str(bruto)], check=True)
    img = Image.open(bruto).convert("RGB")
    img = img.crop(corte) if corte else img.resize((1280, 720), Image.LANCZOS)
    img.save(destino, quality=87)
    bruto.unlink()


def main():
    trabalho, destino = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    saida, clipes = trabalho / "saida", trabalho / "clipes"
    for pasta in (saida, clipes, destino):
        pasta.mkdir(parents=True, exist_ok=True)
    empacotar(trabalho, saida)
    exportar.rodar(saida)
    for pasta, movimento, nome in CLIPES:
        clipe.render(saida / pasta, movimento, clipes / f"{nome}.mp4")
        shutil.copy(clipes / f"{nome}.mp4", destino / f"{nome}.mp4")
    medir.gravar(saida, clipes)
    for origem, t, nome, corte in QUADROS:
        quadro(clipes / f"{origem}.mp4", t, destino / f"{nome}.jpg", corte)
    for letra in variantes.VARIANTES:
        shutil.copy(saida / letra / f"mapa-cena-4-variante-{letra}.tldr", destino)
    pagina.gravar(clipes / "medidas.json", destino)
    sys.stdout.write(f"página em {destino / 'index.html'}\n")


if __name__ == "__main__":
    main()
