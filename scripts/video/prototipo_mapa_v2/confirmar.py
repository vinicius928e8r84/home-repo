import json
import shutil
import sys
from pathlib import Path

import numpy as np

from scripts.video.prototipo_mapa_v2 import clipe, exportar, medir, pagina, refazer

AQUI = Path(__file__).resolve().parent
FIM = 372
TLDR = "mapa-cena-4-padrao-misto.tldr"


def ocupacao(video):
    q = medir.quadro(video, FIM)
    livre = np.ones(q.shape[:2], bool)
    livre[640:, 1250:] = False
    livre[930:1060] = False
    livre[:70, 1400:] = False
    tinta = (np.abs(q - np.median(q[livre], 0)).max(2) > 40) & livre
    ys, xs = np.where(tinta)
    caixa = int(xs.max() - xs.min()) * int(ys.max() - ys.min())
    return {"tinta": round(100 * float(tinta.sum()) / float(livre.sum()), 1), "ocupa": round(100 * caixa / float(livre.sum()))}


def numeros(saida, clipes):
    m = medir.medir("m", saida, clipes)
    hoje, misto = ocupacao(clipes / "atual.mp4"), ocupacao(clipes / "variante-m.mp4")
    return {"medidas": m, "minimos": medir.MINIMOS, "hoje": {**pagina.HOJE, **hoje}, "misto": misto}


def preencher(n):
    m, texto = n["medidas"], (AQUI / "confirmar.html").read_text()
    valores = {"LETRA_HOJE": n["hoje"]["letra_px"], "LETRA": m["letra_px"], "OCUPA_HOJE": n["hoje"]["ocupa"], "OCUPA": n["misto"]["ocupa"],
               "TINTA_HOJE": n["hoje"]["tinta"], "TINTA": n["misto"]["tinta"], "TRACO": m["traco_px"], "LEITURA": m["contraste_leitura"],
               "TITULO": m["contraste_titulo"], "FALHAS": len(m["falhas"])}
    for chave, valor in valores.items():
        texto = texto.replace("{{" + chave + "}}", pagina.numero(valor))
    return texto


def main():
    trabalho, destino = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    saida, clipes = trabalho / "saida", trabalho / "clipes"
    for pasta in (saida, clipes, destino):
        pasta.mkdir(parents=True, exist_ok=True)
    refazer.empacotar(trabalho, saida)
    exportar.rodar(saida, ["m"])
    if not (clipes / "atual.mp4").exists():
        clipe.render(saida / "atual", False, clipes / "atual.mp4")
    clipe.render(saida / "m", False, clipes / "variante-m.mp4")
    n = numeros(saida, clipes)
    (clipes / "medidas-misto.json").write_text(json.dumps(n, indent=1, ensure_ascii=False))
    for origem, nome in (("atual", "hoje"), ("variante-m", "misto")):
        shutil.copy(clipes / f"{origem}.mp4", destino / f"{nome}.mp4")
        refazer.quadro(clipes / f"{origem}.mp4", FIM / clipe.FPS, destino / f"{nome}.jpg", None)
    shutil.copy(saida / "m" / "mapa-cena-4-variante-m.tldr", destino / TLDR)
    (destino / "index.html").write_text(preencher(n))
    sys.stdout.write(f"falhas do padrão misto: {n['medidas']['falhas'] or 'nenhuma'}\npágina em {destino / 'index.html'}\n")


if __name__ == "__main__":
    main()
