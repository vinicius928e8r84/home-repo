import functools
import http.server
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from scripts import pessoal
from scripts.video.mapa import cena as cenas
from scripts.video.mapa import desenho, exportar

TLDRAW = desenho.AQUI / "tldraw"
HTML = '<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="pagina.css"><div id="raiz"></div><script src="pagina.js"></script>'
CARREGADORES = ("--loader:.woff2=dataurl", "--loader:.svg=dataurl", "--loader:.png=dataurl", "--loader:.json=file")
ESPERA_MS = 350
FOLGA = 14
USO = "python -m scripts.video.mapa.fotos TRABALHO CENA.json [CENA.json ...]"


def empacotar(trabalho):
    tld, saida = trabalho / "tld", trabalho / "pagina"
    tld.mkdir(parents=True, exist_ok=True)
    saida.mkdir(parents=True, exist_ok=True)
    for nome in ("package.json", "pagina.jsx"):
        shutil.copy(TLDRAW / nome, tld / nome)
    pacotes = json.loads((TLDRAW / "package.json").read_text(encoding="utf-8"))["dependencies"]
    if not all((tld / "node_modules" / nome).exists() for nome in pacotes):
        subprocess.run(["npm", "install", "--no-audit", "--no-fund", "--loglevel=error"], cwd=tld, check=True)
    subprocess.run([str(tld / "node_modules" / ".bin" / "esbuild"), "pagina.jsx", "--bundle", f"--outfile={saida / 'pagina.js'}", "--jsx=automatic",
                    '--define:process.env.NODE_ENV="production"', *CARREGADORES, "--log-level=warning"],
                   cwd=tld, check=True)
    with (saida / "pagina.css").open("a", encoding="utf-8") as css:
        css.write(desenho.css_da_tela())
    (saida / "index.html").write_text(HTML, encoding="utf-8")
    return saida


def servir(pasta):
    quieto = type("Quieto", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(quieto, directory=str(pasta)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


def abrir_pagina(navegador, porta, quadro):
    pagina = navegador.new_page(viewport={"width": quadro["largura"], "height": quadro["altura"]})
    pagina.goto(f"http://127.0.0.1:{porta}/index.html")
    pagina.evaluate("window.pronto")
    pagina.evaluate("document.fonts.ready.then(() => true)")
    pagina.wait_for_timeout(1500)
    return pagina


def sem_medida(medidas, caminhos):
    return sorted({texto for caminho in caminhos for texto in cenas.ler(caminho).textos()} - set(medidas["larguras"]))


def medir(pagina, caminhos):
    medidas = desenho.larguras_medidas()
    faltam = sem_medida(medidas, caminhos)
    if faltam:
        alvo = pessoal.caminho(".", Path.is_dir) / desenho.LARGURAS_DA_SERIE
        guardado = json.loads(alvo.read_text(encoding="utf-8")) if alvo.is_file() else {"letra_px": medidas["letra_px"], "larguras": {}}
        novas = pagina.evaluate("([textos, px]) => window.medir(textos, px)", [faltam, medidas["letra_px"]])
        guardado["larguras"] = dict(sorted({**guardado["larguras"], **{texto: round(w, 1) for texto, w in novas}}.items()))
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(json.dumps(guardado, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(faltam)


def envelope(caixas, quadro):
    return [max(0, round(min(c[0] for c in caixas)) - FOLGA), max(0, round(min(c[1] for c in caixas)) - FOLGA),
            min(quadro["largura"], round(max(c[2] for c in caixas)) + FOLGA), min(quadro["altura"], round(max(c[3] for c in caixas)) + FOLGA)]


def fotografar(abrir, caminho, trabalho):
    cena = cenas.ler(caminho)
    pasta = trabalho / "fotos" / cena.chave
    pasta.mkdir(parents=True, exist_ok=True)
    doc = json.dumps(cena.documento(cena.nome), ensure_ascii=False, indent=1)
    (pasta / f"{cena.chave}.tldr").write_text(doc, encoding="utf-8")
    pagina = abrir()
    pagina.evaluate("j => window.abrir(j)", doc)
    pagina.wait_for_timeout(2 * ESPERA_MS)
    for n in range(len(cena.passos) + 1):
        exportar.exportar_passo(pagina, n, pasta / f"{n:02d}.png")
    quadro, passos = desenho.estilo()["quadro"], []
    for passo in cena.passos:
        caixas = pagina.evaluate("ids => window.limites(ids)", passo["ids"]) if passo["ids"] else []
        passos.append({"na": passo["na"], "depois": passo["depois"], "vez": passo["vez"], "caixa": envelope(caixas, quadro) if caixas else None})
    pagina.close()
    dados = {"chave": cena.chave, "nome": cena.nome, "cenas": cena.dados["cenas"], "pecas": len(cena.formas), "passos": passos}
    (pasta / "fotos.json").write_text(json.dumps(dados, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return dados


def rodar(trabalho, caminhos):
    from playwright.sync_api import sync_playwright

    servidor = servir(empacotar(trabalho))
    porta, quadro = servidor.server_address[1], desenho.estilo()["quadro"]
    with sync_playwright() as p:
        navegador = p.chromium.launch(args=["--no-sandbox"])
        primeira = abrir_pagina(navegador, porta, quadro)
        medidos = medir(primeira, caminhos)
        primeira.close()
        feitas = [fotografar(lambda: abrir_pagina(navegador, porta, quadro), caminho, trabalho) for caminho in caminhos]
        navegador.close()
    servidor.shutdown()
    return medidos, feitas


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 2:
        sys.stderr.write(f"uso: {USO}\n")
        return 2
    try:
        if sem_medida(desenho.larguras_medidas(), args[1:]):
            pessoal.caminho(".", Path.is_dir)
        medidos, feitas = rodar(Path(args[0]).resolve(), args[1:])
    except pessoal.Falta as erro:
        sys.stderr.write(f"{erro}\n")
        return 2
    sys.stdout.write(f"{medidos} texto(s) medidos no tldraw\n")
    for d in feitas:
        sys.stdout.write(f"{d['chave']}: {len(d['passos'])} passos, {d['pecas']} peças\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
