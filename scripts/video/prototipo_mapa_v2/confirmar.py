import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.video.prototipo_mapa_v2 import clipe, exportar, medir, pagina, refazer

AQUI = Path(__file__).resolve().parent
FIM = 372
TLDR = "mapa-cena-4-padrao-misto.tldr"
FAIXA_HOJE = (655, 725, 500, 1432)
QUADRADA = 16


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


def canto(c):
    lado, vazio = c.shape[0], 1 - c

    def ate(v):
        cheio = np.where(v < 0.02)[0]
        return float(v[:cheio[0]].sum()) if len(cheio) else float(lado)

    ex, ey = ate(vazio[lado - 1]), ate(vazio[:, lado - 1])
    return float(np.sqrt(max(vazio.sum() - (ex + ey) * lado + ex * ey, 0) / (1 - np.pi / 4)))


def raio(video, faixa):
    y0, y1, x0, x1 = faixa
    q = medir.quadro(video, FIM)
    d = np.abs(q[y0:y1, x0:x1] - np.median(q[10:40, 200:400].reshape(-1, 3), 0)).max(2)
    tinta, cols, razoes = np.clip(d / 26.0, 0, 1), np.where((d > 14).any(0))[0], []
    cortes = np.where(np.diff(cols) > 4)[0]
    for a, b in zip(np.r_[cols[0], cols[cortes + 1]], np.r_[cols[cortes], cols[-1]]):
        linhas = np.where((d[:, a:b + 1] > 14).any(1))[0]
        r = tinta[linhas[0]:linhas[-1] + 1, a:b + 1]
        lado = r.shape[0] // 2
        cantos = (r[:lado, :lado], r[:lado, ::-1][:, :lado], r[::-1][:lado, :lado], r[::-1, ::-1][:lado, :lado])
        razoes.append(np.median([canto(c) for c in cantos]) / r.shape[0])
    return round(100 * float(np.median(razoes)))


def faixa_do_misto(pecas):
    caixas = [c for p in json.loads(pecas.read_text()) if p["nome"].startswith("brakes-tag") for c in p["limites"]]
    return (round(min(c[1] for c in caixas)) - 10, round(max(c[1] + c[3] for c in caixas)) + 10,
            round(min(c[0] for c in caixas)) - 10, round(max(c[0] + c[2] for c in caixas)) + 10)


def de_perto(video, faixa, destino):
    y0, y1, x0, _ = faixa
    q = medir.quadro(video, FIM)[y0 - 6:y1 + 6, x0 - 16:x0 + 664].astype(np.uint8)
    Image.fromarray(q).resize((q.shape[1] * 2, q.shape[0] * 2), Image.LANCZOS).save(destino, quality=92)


def numeros(saida, clipes):
    m = medir.medir("m", saida, clipes)
    hoje, misto = ocupacao(clipes / "atual.mp4"), ocupacao(clipes / "variante-m.mp4")
    hoje["raio"], misto["raio"] = raio(clipes / "atual.mp4", FAIXA_HOJE), raio(clipes / "variante-m.mp4", faixa_do_misto(saida / "m" / "pecas.json"))
    return {"medidas": m, "minimos": medir.MINIMOS, "hoje": {**pagina.HOJE, **hoje}, "misto": misto}


def preencher(n):
    m, texto = n["medidas"], (AQUI / "confirmar.html").read_text()
    valores = {"LETRA_HOJE": n["hoje"]["letra_px"], "LETRA": m["letra_px"], "OCUPA_HOJE": n["hoje"]["ocupa"], "OCUPA": n["misto"]["ocupa"],
               "TINTA_HOJE": n["hoje"]["tinta"], "TINTA": n["misto"]["tinta"], "TRACO": m["traco_px"], "LEITURA": m["contraste_leitura"],
               "TITULO": m["contraste_titulo"], "FALHAS": len(m["falhas"]), "RAIO_HOJE": n["hoje"]["raio"], "RAIO": n["misto"]["raio"],
               "RAIO_ANTES": QUADRADA, "VERSAO": n.get("versao", "0")}
    for chave, valor in valores.items():
        texto = texto.replace("{{" + chave + "}}", valor if isinstance(valor, str) else f"{valor:g}")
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
    n["versao"] = hashlib.sha256((clipes / "variante-m.mp4").read_bytes()).hexdigest()[:8]
    de_perto(clipes / "atual.mp4", FAIXA_HOJE, destino / "etiquetas-hoje.jpg")
    de_perto(clipes / "variante-m.mp4", faixa_do_misto(saida / "m" / "pecas.json"), destino / "etiquetas-misto.jpg")
    (clipes / "medidas-misto.json").write_text(json.dumps(n, indent=1, ensure_ascii=False))
    for origem, nome in (("atual", "hoje"), ("variante-m", "misto")):
        shutil.copy(clipes / f"{origem}.mp4", destino / f"{nome}.mp4")
        refazer.quadro(clipes / f"{origem}.mp4", FIM / clipe.FPS, destino / f"{nome}.jpg", None)
    shutil.copy(saida / "m" / "mapa-cena-4-variante-m.tldr", destino / TLDR)
    (destino / "index.html").write_text(preencher(n))
    sys.stdout.write(f"falhas do padrão misto: {n['medidas']['falhas'] or 'nenhuma'}\npágina em {destino / 'index.html'}\n")


if __name__ == "__main__":
    main()
