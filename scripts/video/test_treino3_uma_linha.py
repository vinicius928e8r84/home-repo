import functools
import http.server
import importlib.util
import json
import shutil
import tempfile
import threading
import unittest
import wave
from pathlib import Path

if not importlib.util.find_spec("PIL"):
    raise unittest.SkipTest("sem PIL, o treino não é montado")

from scripts.video.prototipo_kit import marcas
from scripts.video.prototipo_kit import montar as kit
from scripts.video.prototipo_treino3 import montar

TELA = {"width": 1920, "height": 1080}
PASSO_S = 0.3
TAXA_HZ = 8000


class Calado(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def chromium():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


def tempos(texto):
    saida, t = [], 0.1
    for palavra in texto.split():
        saida.append({"t": palavra.strip(".,?"), "ini": round(t + 0.01, 3), "fim": round(t + 0.01 + PASSO_S, 3)})
        t += PASSO_S + 0.01
    return saida


def silencio(destino, segundos):
    with wave.open(str(destino), "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(TAXA_HZ)
        arquivo.writeframes(b"\0\0" * int(TAXA_HZ * segundos))


def sons_do_kit(base: dict) -> dict:
    sons = {}
    for cena in base["cenas"]:
        for ponto in cena["pontos"]:
            for frase in ponto["frases"]:
                marcado = tempos(marcas.simples(frase["linhas"]))
                sons[frase["id"]] = {"marcas": marcado, "duracao": round(marcado[-1]["fim"] + 0.3, 3)}
    return sons


def montar_pagina(saida: Path) -> None:
    base = kit.ler_kit(kit.AQUI / "bloco_d.json")
    proprio = json.loads((montar.AQUI / "treino.json").read_text("utf-8"))
    antigo = {"cenas": [{"cena": c["cena"], "titulo": f"Cena {c['cena']}", "pontos": []} for c in base["cenas"]]}
    sons = sons_do_kit(base)
    pronto = montar.treino(montar.Fontes(base, proprio, antigo, [], frozenset()), sons)
    (saida / "voz").mkdir(parents=True)
    for arquivo in (montar.AQUI / "web").iterdir():
        shutil.copyfile(arquivo, saida / arquivo.name)
    for arquivo in montar.DO_KIT:
        shutil.copyfile(kit.AQUI / "web" / arquivo, saida / arquivo)
    if (montar.HISTORICO / "fontes").is_dir():
        shutil.copytree(montar.HISTORICO / "fontes", saida / "fontes")
    for cena in pronto["cenas"]:
        for ponto in cena["pontos"]:
            for frase in ponto["frases"]:
                silencio(saida / frase["audio"], frase["duracao"])
                silencio(saida / frase["lenta"], frase["duracao"] * 1.25)
    (saida / "dados.js").write_text("window.TREINO = " + json.dumps(pronto, ensure_ascii=False) + ";\n", "utf-8")


PROBLEMAS = """() => {
  const MIN_PX = 22, out = [], L = window.Legenda, T = window.TREINO;
  const frases = T.cenas.flatMap((c) => c.pontos.flatMap((p) => p.frases));
  const linha = document.querySelector("#faixa-frase .linha");
  const medida = document.createElement("span");
  medida.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap;font:" + getComputedStyle(linha).font;
  document.body.append(medida);
  const largura = (t) => { medida.textContent = t; return medida.getBoundingClientRect().width; };
  let inteiras = 0, divididas = 0;
  for (const f of frases) {
    const textos = f.itens.filter((x) => "t" in x).map((x) => x.t);
    const respiros = new Set();
    let n = 0;
    for (const x of f.itens) { if ("t" in x) n += 1; else if ("pausa" in x && n) respiros.add(n - 1); }
    const lista = L.pedacos(f, textos);
    const corrido = lista.every((p, k) => p.de === (k ? lista[k - 1].ate : 0) && p.ate > p.de) && lista[lista.length - 1].ate === textos.length;
    if (!corrido) { out.push(f.id + ": pedaços não cobrem a frase"); continue; }
    const inteira = largura(textos.join(" "));
    if (inteira <= linha.clientWidth - 40 && lista.length !== 1) out.push(f.id + ": cabe inteira e aparece em " + lista.length + " pedaços");
    if (inteira > linha.clientWidth - 24 && lista.length < 2) out.push(f.id + ": não cabe e não foi partida");
    if (lista.length === 1) inteiras += 1; else divididas += 1;
    lista.slice(0, -1).forEach((p) => {
      const k = p.ate - 1;
      if (!/[,;:.!?]$/.test(textos[k]) && !respiros.has(k)) out.push(f.id + ": corta no meio da fala, depois de " + textos[k]);
    });
    for (const p of lista) {
      for (let i = p.de; i < p.ate; i += 1) {
        L.mostrar(f, textos, i);
        const agora = linha.querySelectorAll(".agora");
        if (agora.length !== 1 || agora[0].textContent !== textos[i]) out.push(f.id + ": karaokê não marca " + textos[i]);
        if (linha.textContent.replace(/\\s+/g, " ").trim() !== textos.slice(p.de, p.ate).join(" ")) out.push(f.id + ": a faixa não mostra o pedaço de " + textos[i]);
      }
      const px = parseFloat(getComputedStyle(linha).fontSize);
      if (px < MIN_PX) out.push(f.id + ": fonte " + px);
      if (linha.scrollWidth > linha.clientWidth) out.push(f.id + ": estoura a largura");
      if (getComputedStyle(linha).whiteSpace !== "nowrap" || linha.getBoundingClientRect().height - 16 > px * 1.5) out.push(f.id + ": quebra em mais de uma linha");
    }
  }
  return { out, cenas: T.cenas.map((c) => c.cena), total: frases.length, inteiras, divididas, largura: linha.clientWidth };
}"""

TOCANDO = """async (segundos) => {
  const vistos = new Set(), pedacos = new Set();
  const fim = performance.now() + segundos * 1000;
  while (performance.now() < fim) {
    const agora = document.querySelector("#faixa-frase .agora");
    if (agora) vistos.add(agora.textContent);
    pedacos.add(document.querySelector("#faixa-frase .linha").textContent.trim());
    await new Promise((r) => setTimeout(r, 40));
  }
  return { palavras: vistos.size, pedacos: pedacos.size };
}"""


@unittest.skipUnless(chromium(), "precisa do Playwright e do Chromium")
class FraseEmUmaLinha(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.pasta.cleanup)
        saida = Path(cls.pasta.name) / "pagina"
        montar_pagina(saida)
        gerente = functools.partial(Calado, directory=str(saida))
        cls.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gerente)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.http.server_close)
        cls.addClassCleanup(cls.http.shutdown)
        cls.p = chromium()().start()
        cls.addClassCleanup(cls.p.stop)
        cls.navegador = cls.p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        cls.addClassCleanup(cls.navegador.close)

    def abrir(self, consulta=""):
        pagina = self.navegador.new_page(viewport=TELA)
        self.addCleanup(pagina.close)
        pagina.goto(f"http://127.0.0.1:{self.http.server_address[1]}/index.html{consulta}")
        pagina.wait_for_selector("#faixa-frase .linha")
        return pagina

    def tocar(self, frase, segundos):
        pagina = self.abrir(f"?f={frase}&passo=frase")
        pagina.click("#tocar")
        return pagina.evaluate(TOCANDO, segundos)

    def test_toda_frase_das_cenas_9_a_12_aparece_inteira_ou_partida_so_quando_nao_cabe(self):
        r = self.abrir().evaluate(PROBLEMAS)
        self.assertEqual(r["out"], [])
        self.assertEqual(r["cenas"], [9, 10, 11, 12])
        self.assertGreaterEqual(r["inteiras"], 30)
        self.assertGreaterEqual(r["divididas"], 3)
        self.assertGreater(r["largura"], 1400)

    def test_o_guia_das_marcas_nao_divide_o_id_com_a_faixa(self):
        pagina = self.abrir()
        self.assertEqual(pagina.evaluate("document.querySelectorAll('#legenda').length"), 1)
        self.assertEqual(pagina.evaluate("document.querySelector('#faixa-frase').tagName"), "DIV")
        self.assertGreaterEqual(pagina.evaluate("document.querySelector('dl#legenda').children.length"), 5)

    def test_a_faixa_acompanha_a_fala_palavra_por_palavra(self):
        r = self.tocar("c9-p1-f1", 4)
        self.assertGreaterEqual(r["palavras"], 5)

    def test_frase_partida_troca_de_pedaco_enquanto_toca(self):
        r = self.tocar("c9-p2-d2", 8)
        self.assertGreaterEqual(r["pedacos"], 2)

    def problemas_com(self, js="", css=""):
        pagina = self.abrir()
        if css:
            pagina.add_style_tag(content=css)
        if js:
            pagina.evaluate("() => { " + js + " }")
        return pagina.evaluate(PROBLEMAS)["out"]

    def test_mutante_fonte_abaixo_de_22px_reprova(self):
        self.assertTrue(any("fonte" in x for x in self.problemas_com(css="#faixa-frase .linha { font-size: 18px !important; }")))

    def test_mutante_linha_que_quebra_reprova(self):
        self.assertTrue(any("quebra" in x for x in self.problemas_com(css="#faixa-frase .linha { white-space: normal !important; }")))

    def test_mutante_pedaco_sem_corte_estoura_a_largura(self):
        achados = self.problemas_com("window.Legenda.pedacos = (f, t) => [{ de: 0, ate: t.length }];")
        self.assertTrue(any("estoura" in x or "não foi partida" in x for x in achados))

    def test_mutante_uma_palavra_por_pedaco_reprova(self):
        achados = self.problemas_com("window.Legenda.pedacos = (f, t) => t.map((x, i) => ({ de: i, ate: i + 1 }));")
        self.assertTrue(any("cabe inteira" in x for x in achados))

    def test_mutante_corte_no_meio_da_fala_reprova(self):
        achados = self.problemas_com("window.Legenda.pedacos = (f, t) => t.length > 12 ? [{ de: 0, ate: 3 }, { de: 3, ate: t.length }] : [{ de: 0, ate: t.length }];")
        self.assertTrue(any("meio da fala" in x or "cabe inteira" in x for x in achados))

    def test_mutante_cena_12_sem_corte_reprova(self):
        achados = self.problemas_com("const o = window.Legenda.pedacos; window.Legenda.pedacos = (f, t) => (f.id.startsWith('c12') ? [{ de: 0, ate: t.length }] : o(f, t));")
        self.assertTrue(any(x.startswith("c12") for x in achados))

    def test_mutante_faixa_parada_durante_a_reproducao_reprova(self):
        pagina = self.abrir("?f=c9-p1-f1&passo=frase")
        pagina.evaluate("() => { window.Legenda.mostrar = () => {}; }")
        pagina.click("#tocar")
        self.assertLess(pagina.evaluate(TOCANDO, 3)["palavras"], 2)


if __name__ == "__main__":
    unittest.main()
