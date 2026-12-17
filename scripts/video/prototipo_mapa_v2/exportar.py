import base64
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

from scripts.video.prototipo_mapa_v2 import variantes

CAIXA = [0, 0, 1920, 1080]
HTML = '<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="pagina.css"><div id="raiz"></div><script src="pagina.js"></script>'


def servir(pasta):
    (pasta / "index.html").write_text(HTML)
    quieto = type("Quieto", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(quieto, directory=str(pasta)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


def png(pagina, ids, fundo, destino):
    r = pagina.evaluate("([ids, caixa, fundo]) => window.exportar(ids, caixa, fundo)", [ids, CAIXA, fundo])
    destino.write_bytes(base64.b64decode(r["url"].split(",", 1)[1]))


def medir(pagina):
    pedidos = variantes.pedidos()
    pagina.evaluate("j => window.abrir(j)", json.dumps(variantes.montar("a").documento()))
    pagina.evaluate("document.fonts.ready.then(() => true)")
    pagina.wait_for_timeout(1500)
    medidas = dict(pagina.evaluate("itens => window.medir(itens)", pedidos))
    variantes.LARGURAS.write_text(json.dumps(medidas, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def exportar(pagina, letra, saida):
    mapa = variantes.montar(letra)
    pasta = saida / letra
    pasta.mkdir(parents=True, exist_ok=True)
    doc = json.dumps(mapa.documento(), ensure_ascii=False)
    (pasta / f"mapa-cena-4-variante-{letra}.tldr").write_text(doc)
    pagina.evaluate("j => window.abrir(j)", doc)
    pagina.wait_for_timeout(400)
    pecas = []
    for i, peca in enumerate(mapa.pecas):
        png(pagina, peca["ids"], False, pasta / f"peca-{i:02d}.png")
        pecas.append({**peca, "arquivo": f"peca-{i:02d}.png", "limites": pagina.evaluate("ids => window.limites(ids)", peca["ids"])})
    png(pagina, [i for p in mapa.pecas for i in p["ids"]], False, pasta / "tudo.png")
    (pasta / "pecas.json").write_text(json.dumps(pecas, indent=1, ensure_ascii=False))
    return len(pecas)


def rodar(saida, letras=None):
    servidor = servir(saida)
    with sync_playwright() as p:
        navegador = p.chromium.launch(args=["--no-sandbox"])
        pagina = navegador.new_page(viewport={"width": 1920, "height": 1080})
        pagina.goto(f"http://127.0.0.1:{servidor.server_address[1]}/index.html")
        pagina.evaluate("window.pronto")
        medir(pagina)
        for letra in letras or variantes.VARIANTES:
            sys.stdout.write(f"variante {letra}: {exportar(pagina, letra, saida)} peças\n")
        navegador.close()
    servidor.shutdown()


if __name__ == "__main__":
    rodar(Path(sys.argv[1]))
