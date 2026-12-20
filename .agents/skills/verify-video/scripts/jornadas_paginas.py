import json

import jornada
from playwright.sync_api import sync_playwright

ESPIAO_DE_SOM = """
window.__som = {fontes: 0, contextos: []};
const Start = AudioBufferSourceNode.prototype.start;
AudioBufferSourceNode.prototype.start = function (...a) { window.__som.fontes += 1; if (!window.__som.contextos.includes(this.context)) window.__som.contextos.push(this.context); return Start.apply(this, a); };
"""


def nova_pagina(navegador, largura=1300, altura=900, espiao=False):
    pagina = navegador.new_context(viewport={"width": largura, "height": altura}).new_page()
    pagina.set_default_timeout(8000)
    if espiao:
        pagina.add_init_script(ESPIAO_DE_SOM)
    return pagina


MEDIR_FRASE = """
(() => {
  const janela = document.querySelector('.janela');
  const frase = document.querySelector('.frase');
  const caixa = janela.getBoundingClientRect();
  const retangulos = [];
  const andador = document.createTreeWalker(frase, NodeFilter.SHOW_TEXT);
  for (let no = andador.nextNode(); no; no = andador.nextNode()) {
    const faixa = document.createRange();
    faixa.selectNodeContents(no);
    retangulos.push(...faixa.getClientRects());
  }
  const caixas = retangulos.filter(r => r.width > 0 && r.height > 0).sort((a, b) => a.top - b.top);
  let linhas = 0, fundo = -Infinity;
  for (const r of caixas) {
    if (r.top >= fundo - r.height / 2) linhas += 1;
    fundo = Math.max(fundo, r.bottom);
  }
  const direita = Math.max(...caixas.map(r => r.right)), embaixo = Math.max(...caixas.map(r => r.bottom));
  return {linhas, direita: Math.round(direita), embaixo: Math.round(embaixo), janela: [Math.round(caixa.right), Math.round(caixa.bottom)], rolagem: [janela.scrollWidth, janela.clientWidth],
          cortada: direita > caixa.right + 0.5 || embaixo > caixa.bottom + 0.5 || janela.scrollWidth > janela.clientWidth};
})()
"""


def medir_frase(pagina, largura, altura):
    pagina.set_viewport_size({"width": largura, "height": altura})
    pagina.wait_for_timeout(400)
    return pagina.evaluate(MEDIR_FRASE)


def checar_frase_da_faixa(j, navegador, base):
    pagina = nova_pagina(navegador, 1920, 1080)
    pagina.goto(f"{base}/faixa.html?cena=9&janela=1")
    pagina.wait_for_selector(".frase")
    grande = medir_frase(pagina, 1920, 1080)
    j.foto(pagina, "frase-1920x1080")
    j.efeito("frase_1920x1080", grande)
    j.exigir(grande["linhas"] == 1 and not grande["cortada"], "a primeira frase da faixa a 1920x1080 cabe em uma linha, sem corte", grande)
    aberta = medir_frase(pagina, 720, 200)
    j.foto(pagina, "frase-720x200")
    j.efeito("frase_720x200", aberta)
    j.exigir(not aberta["cortada"], "a primeira frase da faixa a 720x200 cabe inteira na janela, sem corte", aberta)
    pagina.context.close()


def quadros_da_cena_5(j, pagina):
    pagina.click('[data-aba="5"]')
    pagina.wait_for_selector("#quadro")
    j.foto(pagina, "kit-cena-5-passo-1")
    j.exigir(pagina.inner_text("#quadro-n") == "Step 1 of 29", "a cena 5 abre no passo 1 de 29 quadros", pagina.inner_text("#quadro-n"))
    for passo in (2, 3, 4):
        pagina.keyboard.press("Alt+ArrowRight")
        pagina.wait_for_function("(n) => document.getElementById('quadro-n').textContent.startsWith('Step ' + n + ' ')", arg=passo)
        pagina.wait_for_function("document.getElementById('quadro').complete && document.getElementById('quadro').naturalWidth === 1920")
        j.foto(pagina, f"kit-cena-5-passo-{passo}")
    arquivo = pagina.get_attribute("#quadro", "src")
    j.efeito("quadro_da_cena_5", (pagina.inner_text("#quadro-n"), pagina.inner_text("#quadro-peca"), arquivo))
    j.exigir(arquivo.endswith("quadros/cena-05/04.png") and pagina.inner_text("#quadro-n") == "Step 4 of 29", "Alt+→ três vezes leva ao passo 4 da cena 5, com o PNG 1920 de largura carregado", (arquivo, pagina.inner_text("#quadro-n")))
    pagina.keyboard.press("Alt+ArrowLeft")
    pagina.wait_for_function("document.getElementById('quadro-n').textContent.startsWith('Step 3 ')")


def kit(j, corrida):
    base = f"http://127.0.0.1:{corrida['portas']['kit']}"
    with sync_playwright() as p:
        navegador = jornada.navegador(p)
        pagina = nova_pagina(navegador)
        pagina.goto(f"{base}/index.html")
        j.foto(pagina, "kit-cena-9")
        j.exigir("Run the skill" in pagina.inner_text("body"), "o kit abre na cena 9, Run the skill")
        cortes = pagina.evaluate("document.querySelectorAll('.fala .corte').length")
        esperados = pagina.evaluate("window.KIT.cenas.filter((c) => c.cena === 9).flatMap((c) => c.pontos.flatMap((p) => p.frases.flatMap((f) => f.cortes))).length")
        j.efeito("cortes_no_kit", (cortes, esperados))
        j.exigir(esperados > 0 and cortes == esperados, "o kit mostra um marcador de nova tomada em cada frase cortada", (cortes, esperados))
        quadros_da_cena_5(j, pagina)
        pagina.get_by_text("Scene 11", exact=False).first.click()
        pagina.wait_for_timeout(300)
        j.foto(pagina, "kit-cena-11")
        j.exigir("Test coverage" in pagina.inner_text("body"), "clicar na aba Scene 11 mostra Test coverage", pagina.inner_text("body")[:120])
        elo = pagina.get_by_role("link", name="Open the practice page").first
        j.efeito("elo_do_treino", elo.get_attribute("href"))
        j.exigir(elo.get_attribute("href") and "8446" in elo.get_attribute("href"), "o link do treino aponta para a porta 8446 (só lido, nunca aberto)", elo.get_attribute("href"))
        pagina.goto(f"{base}/faixa.html")
        j.foto(pagina, "faixa-lancador")
        with pagina.context.expect_page() as aberta:
            pagina.click("#pequena")
        faixa = aberta.value
        faixa.set_default_timeout(8000)
        faixa.wait_for_timeout(800)
        j.exigir("janela=1" in faixa.url, "a janela pequena da faixa abre", faixa.url)
        j.foto(faixa, "faixa-aberta")
        quadros = faixa.evaluate("document.querySelectorAll('.frase').length")
        previstos = faixa.evaluate("(() => { const c = window.KIT.cenas.find((x) => x.cena === 9); const f = c.pontos.flatMap((p) => p.frases); return f.length + f.reduce((n, x) => n + x.cortes.length, 0); })()")
        j.efeito("frases_da_faixa", (quadros, previstos))
        j.exigir(quadros == previstos, "a faixa mostra cada pedaço de frase cortada como uma frase própria", (quadros, previstos))
        faixa.keyboard.press("Space")
        faixa.wait_for_timeout(1200)
        j.exigir(faixa.inner_text("#contagem").split()[0] in ("4", "3"), "Space começa a contagem de 5 s", faixa.inner_text("#contagem"))
        faixa.wait_for_timeout(5500)
        j.foto(faixa, "faixa-correndo")
        tempo = faixa.inner_text("#estado")
        j.efeito("estado_depois_da_contagem", tempo)
        j.exigir(not tempo.startswith("0:00"), "depois da contagem o relógio da faixa anda", tempo)
        antes = faixa.inner_text("#ppm")
        faixa.keyboard.press("+")
        j.exigir(faixa.inner_text("#ppm") != antes, "a tecla + muda o ritmo", (antes, faixa.inner_text("#ppm")))
        faixa.keyboard.press("2")
        faixa.wait_for_timeout(300)
        j.foto(faixa, "faixa-passada-2")
        faixa.click("#prosodia")
        faixa.click("#letra-mais")
        faixa.click("#fundo")
        faixa.wait_for_timeout(300)
        j.foto(faixa, "faixa-marks-letra-fundo")
        guardado = faixa.evaluate("JSON.stringify(Object.fromEntries(Object.entries(localStorage)))")
        j.efeito("localstorage_da_faixa", guardado)
        j.exigir(guardado != "{}", "tamanho, fundo e marcas ficam guardados no navegador")
        checar_frase_da_faixa(j, navegador, base)
        navegador.close()


def mapa(j, corrida):
    if "mapa" not in corrida["portas"]:
        j.linha(False, "sem página do tldraw: ponha VERIFY_VIDEO_MAPAS e suba outra corrida")
        return
    url = f"http://127.0.0.1:{corrida['portas']['mapa']}/index.html?tudo=1&foco=1&reset=1"
    with sync_playwright() as p:
        navegador = jornada.navegador(p)
        pagina = nova_pagina(navegador, 1500, 900)
        pagina.goto(url)
        pagina.wait_for_function("window.tldrawReady || window.editor", timeout=30000)
        pagina.wait_for_timeout(2000)
        j.foto(pagina, "mapa-cena-aberta")
        j.exigir("Test coverage" in pagina.inner_text("body"), "o mapa abre com o título da cena", pagina.inner_text("body")[:100])
        formas = pagina.evaluate("window.editor.getCurrentPageShapes().length")
        pagina.keyboard.press("d")
        pagina.mouse.move(300, 500)
        pagina.mouse.down()
        pagina.mouse.move(500, 560, steps=8)
        pagina.mouse.move(700, 500, steps=8)
        pagina.mouse.up()
        pagina.keyboard.press("Escape")
        pagina.wait_for_timeout(500)
        depois = pagina.evaluate("window.editor.getCurrentPageShapes().length")
        j.efeito("formas", {"antes": formas, "depois_do_traco": depois})
        j.exigir(depois == formas + 1, "a tecla D e o arrasto do mouse desenham um traço", (formas, depois))
        j.foto(pagina, "mapa-com-traco")
        pagina.keyboard.press("Shift+1")
        pagina.wait_for_timeout(500)
        j.foto(pagina, "mapa-shift-1")
        pagina.keyboard.press("Alt+ArrowRight")
        pagina.wait_for_timeout(800)
        pagina.keyboard.press("Alt+ArrowLeft")
        pagina.wait_for_timeout(800)
        pagina.goto(url.replace("&reset=1", ""))
        pagina.wait_for_function("window.tldrawReady || window.editor", timeout=30000)
        pagina.wait_for_timeout(2000)
        recarregado = pagina.evaluate("window.editor.getCurrentPageShapes().length")
        j.exigir(recarregado == depois, "o traço continua depois de recarregar a página", (depois, recarregado))
        j.foto(pagina, "mapa-recarregado")
        navegador.close()


def treino(j, corrida):
    if "treino" not in corrida["portas"]:
        if corrida.get("treino_codigo"):
            j.linha(False, f"o treino foi pedido em {corrida['treino_codigo']} e não subiu: veja montar-treino.txt na pasta da corrida")
        else:
            j.pulada("este checkout não tem prototipo_treino3 (vive em pi/treino3); suba com --treino-codigo <worktree> para provar")
        return
    base = f"http://127.0.0.1:{corrida['portas']['treino']}/index.html"
    with sync_playwright() as p:
        navegador = jornada.navegador(p)
        pagina = nova_pagina(navegador, 1400, 950, espiao=True)
        pagina.goto(base)
        pagina.wait_for_selector("#abas button, #abas a")
        j.foto(pagina, "treino-aberto")
        pagina.get_by_role("button", name="Scene 10", exact=False).first.click()
        pagina.wait_for_timeout(300)
        j.foto(pagina, "treino-cena-10")
        pagina.click("#tocar")
        pagina.wait_for_timeout(2500)
        som = pagina.evaluate("({fontes: window.__som.fontes, estado: window.__som.contextos.map(c => c.state), t: window.__som.contextos.map(c => c.currentTime)})")
        j.efeito("som", som)
        j.exigir(som["fontes"] > 0 and "running" in som["estado"], "Play agenda áudio e o contexto de som está running", som)
        j.exigir(som["t"] and som["t"][0] > 1, "o relógio do áudio anda", som)
        j.foto(pagina, "treino-tocando")
        pagina.keyboard.press("Space")
        pagina.keyboard.press("s")
        pagina.keyboard.press("m")
        pagina.keyboard.press("l")
        pagina.keyboard.press("ArrowRight")
        pagina.wait_for_timeout(300)
        guardado = json.loads(pagina.evaluate("localStorage.getItem('treino-v3')"))
        j.efeito("localstorage", guardado)
        j.exigir(guardado.get("vel") == 0.8 and guardado.get("prosodia") is True, "S e M mudam velocidade e marks+ e ficam guardados", guardado)
        j.foto(pagina, "treino-velocidade-marks")
        navegador.close()
    j.nota("NÃO provado aqui: Record e a comparação com o Whisper (precisam do servidor com 3,5 GB e de um microfone)")
