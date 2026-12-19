import collections
import json

from scripts.video import votar_navegador
from scripts.video.voz_texto import Achado

REGRA = "faixa-duas-linhas"
VIEWPORT = {"width": 720, "height": 200}
CONSULTA = "janela=1"
LETRA_MINIMA_PX = 24
PALAVRAS_POR_LINHA = (2, 5)
TECLA = "ArrowRight"
PASSOS_MAXIMOS = 60
ESPERA_MS = 200
CENA = "[data-faixa-cena], #rolo"
FRASE = "[data-faixa-frase], .frase"
NUMERO = "#onde"
BOTAO = "[data-faixa-proxima], #cena-depois"
Opcoes = collections.namedtuple("Opcoes", "cena frase numero botao tecla guardado", defaults=(CENA, FRASE, NUMERO, BOTAO, TECLA, None))
OPCOES = Opcoes()
LER = """([cena, frase, numero]) => {
  const visivel = e => e.checkVisibility({ visibilityProperty: true }) && e.getClientRects().length > 0;
  const MARCAS = /[\\^_~*\\/↘↗()\\[\\]]/g;
  const so_marca = t => t.replace(MARCAS, "").trim() === "";
  const retangulos = f => {
    const base = parseFloat(getComputedStyle(f).fontSize);
    const achados = [];
    const andador = document.createTreeWalker(f, NodeFilter.SHOW_TEXT);
    for (let no = andador.nextNode(); no; no = andador.nextNode()) {
      const pai = no.parentElement;
      if (so_marca(no.data) || !visivel(pai) || parseFloat(getComputedStyle(pai).fontSize) < base * 0.6) continue;
      const faixa = document.createRange();
      faixa.selectNodeContents(no);
      for (const r of faixa.getClientRects()) if (r.width > 0) achados.push(r);
    }
    return achados.sort((a, b) => a.top - b.top);
  };
  const linhas = rects => {
    const lista = [];
    for (const r of rects) {
      const meio = (r.top + r.bottom) / 2;
      const ultima = lista[lista.length - 1];
      if (ultima && meio >= ultima.top && meio <= ultima.bottom) {
        ultima.top = Math.min(ultima.top, r.top);
        ultima.bottom = Math.max(ultima.bottom, r.bottom);
      } else lista.push({ top: r.top, bottom: r.bottom });
    }
    return lista;
  };
  const palavras = u => {
    const ps = u.querySelectorAll(".p");
    if (ps.length) return ps.length;
    return u.textContent.replace(MARCAS, "").split(/\\s+/).filter(Boolean).length;
  };
  const numero_da = (c, i) => {
    const atributo = c.getAttribute("data-faixa-cena");
    if (atributo) return atributo;
    const ponto = document.querySelector(numero);
    const digitos = ponto && ponto.textContent.match(/\\d+/);
    return digitos ? digitos[0] : String(i + 1);
  };
  return Array.from(document.querySelectorAll(cena)).filter(visivel).map((c, i) => ({
    cena: numero_da(c, i),
    frases: Array.from(c.querySelectorAll(frase)).filter(visivel).map(f => {
      const l = linhas(retangulos(f));
      const janela = f.closest("#janela, [data-faixa-janela]");
      const unidades = f.querySelectorAll(".linha, [data-faixa-linha]");
      const ps = Array.from(f.querySelectorAll(".p")).map(p => p.textContent);
      return {
        texto: ps.length ? ps.join(" ") : f.textContent.replace(MARCAS, "").replace(/\\s+/g, " ").trim(),
        px: parseFloat(getComputedStyle(f).fontSize),
        linhas: l.length,
        alto: l.length ? l[l.length - 1].bottom - l[0].top : 0,
        janela: janela ? janela.clientHeight : innerHeight,
        palavras: (unidades.length ? Array.from(unidades) : [f]).map(palavras),
      };
    }),
  }));
}"""
GUARDAR = "(itens) => { for (const [k, v] of Object.entries(itens)) localStorage.setItem(k, JSON.stringify(v)); }"


def ler_tela(pagina, opcoes=OPCOES):
    return pagina.evaluate(LER, [opcoes.cena, opcoes.frase, opcoes.numero])


def avancar(pagina, opcoes):
    botao = pagina.query_selector(opcoes.botao) if opcoes.botao else None
    if botao is not None and botao.is_visible() and botao.is_enabled():
        botao.click()
        return f"o botão {opcoes.botao}"
    pagina.keyboard.press(opcoes.tecla)
    return f"a tecla {opcoes.tecla}"


def percorrer(pagina, opcoes=OPCOES):
    telas = []
    vistas = set()
    for _ in range(PASSOS_MAXIMOS):
        atuais = ler_tela(pagina, opcoes)
        if len(atuais) != 1:
            telas.append({"cena": atuais[0]["cena"] if atuais else None, "visiveis": len(atuais), "frases": []})
            break
        if atuais[0]["cena"] in vistas:
            break
        vistas.add(atuais[0]["cena"])
        telas.append({**atuais[0], "visiveis": 1})
        telas[-1]["avanco"] = avancar(pagina, opcoes)
        pagina.wait_for_timeout(ESPERA_MS)
    return telas


def defeitos_da_frase(onde, frase):
    achados = []
    palavras = sum(frase["palavras"])
    trecho = frase["texto"][:60]
    if frase["px"] < LETRA_MINIMA_PX:
        achados.append(Achado(onde, REGRA, f"letra de {frase['px']:g} px, abaixo de {LETRA_MINIMA_PX}: {trecho}"))
    if frase["alto"] > frase["janela"]:
        achados.append(Achado(onde, REGRA, f"a frase de {palavras} palavras ocupa {frase['alto']:g} px em {frase['linhas']} linhas e a janela tem {frase['janela']:g} px: não cabe inteira: {trecho}"))
    for n in frase["palavras"]:
        if not PALAVRAS_POR_LINHA[0] <= n <= PALAVRAS_POR_LINHA[1]:
            achados.append(Achado(onde, REGRA, f"linha de {n} palavras, fora de {PALAVRAS_POR_LINHA[0]} a {PALAVRAS_POR_LINHA[1]}: {trecho}"))
    return achados


def defeitos(telas):
    achados = []
    for tela in telas:
        onde = f"c{tela['cena']}" if tela["visiveis"] == 1 else "faixa"
        if tela["visiveis"] != 1:
            achados.append(Achado(onde, REGRA, f"{tela['visiveis'] or 'nenhuma'} cena(s) visível(is); a faixa mostra uma cena por vez"))
            continue
        if not tela["frases"]:
            achados.append(Achado(onde, REGRA, "a cena não mostra nenhuma frase"))
        for numero, frase in enumerate(tela["frases"], 1):
            achados += defeitos_da_frase(f"{onde}-f{numero}", frase)
    boas = [t for t in telas if t["visiveis"] == 1]
    if len(boas) < 2:
        avanco = boas[0]["avanco"] if boas else "o avanço"
        achados.append(Achado("faixa", REGRA, f"{avanco} não troca a cena: a faixa ficou na mesma cena"))
    return achados


def cenas_da_faixa(telas):
    return {int(t["cena"]) for t in telas if t["visiveis"] == 1 and str(t["cena"]).isdigit()}


def com_consulta(endereco):
    return endereco + ("&" if "?" in endereco else "?") + CONSULTA


def medir(endereco, opcoes=OPCOES):
    executavel = votar_navegador.achar_chromium()
    votar_navegador.limitar_a_dois_nucleos()
    with votar_navegador.abrir_playwright() as pw:
        navegador = pw.chromium.launch(executable_path=executavel, headless=True, args=votar_navegador.ARGUMENTOS)
        try:
            pagina = navegador.new_context(viewport=VIEWPORT).new_page()
            if opcoes.guardado:
                pagina.add_init_script(f"({GUARDAR})({json.dumps(opcoes.guardado)})")
            pagina.goto(com_consulta(endereco), wait_until="load", timeout=votar_navegador.ESPERA_MS * 5)
            pagina.evaluate("document.fonts.ready.then(() => true)")
            pagina.wait_for_timeout(ESPERA_MS)
            return percorrer(pagina, opcoes)
        finally:
            navegador.close()
