from scripts.video import votar_navegador
from scripts.video.voz_texto import Achado

REGRA = "cola-duas-linhas"
VIEWPORT = {"width": 1920, "height": 1080}
LETRA_MINIMA_PX = 40
LINHAS_MAXIMAS = 2
TECLA = "ArrowRight"
PASSOS_MAXIMOS = 60
ESPERA_MS = 200
CENA = "[data-cola-cena]"
FRASE = "[data-cola-frase]"
LER = """([cena, frase]) => {
  const visivel = e => e.checkVisibility({ visibilityProperty: true }) && e.getClientRects().length > 0;
  const linhas = e => {
    const r = document.createRange();
    r.selectNodeContents(e);
    return new Set(Array.from(r.getClientRects()).map(x => Math.round(x.top / 4))).size;
  };
  return Array.from(document.querySelectorAll(cena)).filter(visivel).map((c, i) => ({
    cena: c.getAttribute("data-cola-cena") || c.id || String(i + 1),
    frases: Array.from(c.querySelectorAll(frase)).filter(visivel).map(f => ({
      texto: f.textContent.trim(), px: parseFloat(getComputedStyle(f).fontSize), linhas: linhas(f),
    })),
  }));
}"""


def ler_tela(pagina, seletores=(CENA, FRASE)):
    return pagina.evaluate(LER, list(seletores))


def percorrer(pagina, tecla=TECLA, seletores=(CENA, FRASE)):
    telas = []
    vistas = set()
    for _ in range(PASSOS_MAXIMOS):
        atuais = ler_tela(pagina, seletores)
        if len(atuais) != 1:
            telas.append({"cena": atuais[0]["cena"] if atuais else None, "visiveis": len(atuais), "frases": []})
            break
        if atuais[0]["cena"] in vistas:
            break
        vistas.add(atuais[0]["cena"])
        telas.append({**atuais[0], "visiveis": 1})
        pagina.keyboard.press(tecla)
        pagina.wait_for_timeout(ESPERA_MS)
    return telas


def defeitos(telas, tecla=TECLA):
    achados = []
    for tela in telas:
        onde = f"c{tela['cena']}" if tela["visiveis"] == 1 else "cola"
        if tela["visiveis"] != 1:
            achados.append(Achado(onde, REGRA, f"{tela['visiveis'] or 'nenhuma'} cena(s) visível(is); a cola mostra uma cena por vez"))
            continue
        if not tela["frases"]:
            achados.append(Achado(onde, REGRA, "a cena não mostra nenhuma frase"))
        for numero, frase in enumerate(tela["frases"], 1):
            palavras = len(frase["texto"].split())
            if frase["linhas"] > LINHAS_MAXIMAS:
                achados.append(Achado(f"{onde}-f{numero}", REGRA, f"a frase de {palavras} palavras ocupa {frase['linhas']} linhas, acima de {LINHAS_MAXIMAS}: {frase['texto'][:60]}"))
            if frase["px"] < LETRA_MINIMA_PX:
                achados.append(Achado(f"{onde}-f{numero}", REGRA, f"letra de {frase['px']:g} px, abaixo de {LETRA_MINIMA_PX}: {frase['texto'][:60]}"))
    if len([t for t in telas if t["visiveis"] == 1]) < 2:
        achados.append(Achado("cola", REGRA, f"a tecla {tecla} não troca a cena: a cola ficou na mesma cena"))
    return achados


def cenas_da_cola(telas):
    return {int(t["cena"]) for t in telas if t["visiveis"] == 1 and str(t["cena"]).isdigit()}


def medir(endereco, tecla=TECLA, seletores=(CENA, FRASE)):
    executavel = votar_navegador.achar_chromium()
    votar_navegador.limitar_a_dois_nucleos()
    with votar_navegador.abrir_playwright() as pw:
        navegador = pw.chromium.launch(executable_path=executavel, headless=True, args=votar_navegador.ARGUMENTOS)
        try:
            pagina = navegador.new_context(viewport=VIEWPORT).new_page()
            pagina.goto(endereco, wait_until="load", timeout=votar_navegador.ESPERA_MS * 5)
            return percorrer(pagina, tecla, seletores)
        finally:
            navegador.close()
