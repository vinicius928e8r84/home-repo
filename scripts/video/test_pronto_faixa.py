import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from scripts.video import pronto, pronto_faixa, votar_navegador

REAL = "/tmp/protos-web/kit-bloco-d"
RAMO_REAL = "pi/kit-faixa2"
CAMINHO_REAL = "scripts/video/prototipo_kit/web/faixa.js"
VIEWPORT_ALTURA = pronto_faixa.VIEWPORT["height"]
GUARDADO = "teste-faixa"
LINHAS = ["So look at this", "do you see it", "right here on screen"]
PAGINA = """<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;font:15px/1.5 sans-serif}} #faixa{{display:flex;flex-direction:column;height:100vh}}
#janela{{flex:1 1 auto;min-height:0;overflow:hidden}} #rolo{{padding:5px 14px 0;font:500 24px/1.42 sans-serif}}
.linha{{display:inline}} .w{{white-space:nowrap}} .elo{{display:inline-block;position:relative;width:.4em;height:.7em}}
.elo i{{position:absolute;left:50%;bottom:.66em;font:600 max(9px,.4em)/1 monospace;white-space:nowrap}}
.pe{{display:flex;gap:4px;padding:2px 5px;font:11px/1.4 monospace}}
</style></head><body><div id="faixa"><div id="janela"><div id="rolo"></div></div>
<div class="pe"><span id="onde"></span><button id="cena-antes">◂</button><button id="cena-depois">▸</button></div></div>
<script>
const cenas = {cenas}; let i = 0;
const guardado = JSON.parse(localStorage.getItem("{guardado}") || "{{}}");
const rolo = document.getElementById("rolo");
if (guardado.letra) rolo.style.fontSize = guardado.letra + "px";
function mostrar() {{
  document.getElementById("onde").textContent = "Scene " + cenas[i].n + " · 1/" + cenas[i].pontos;
  rolo.innerHTML = cenas[i].html;
}}
document.getElementById("cena-depois").addEventListener("click", () => {{ i = (i + 1) % cenas.length; mostrar(); }});
document.getElementById("cena-antes").addEventListener("click", () => {{ i = (i + cenas.length - 1) % cenas.length; mostrar(); }});
document.addEventListener("keydown", e => {{ if (e.key === "ArrowRight") rolo.dataset.grupo = String(Number(rolo.dataset.grupo || 0) + 1); }});
mostrar();
</script></body></html>"""


def palavra(texto):
    if "+" in texto:
        letra, resto = texto.split("+")
        return f'<span class="w"><span class="elo"><i>{letra}</i></span><span class="p">{resto}</span></span>'
    return f'<span class="w"><span class="p">{texto}</span></span>'


def frase(linhas, marca=""):
    corpo = " ".join('<span class="linha">' + " ".join(palavra(p) for p in l.split()) + "</span>" for l in linhas)
    return f'<span class="frase">{corpo}{marca}</span> '


def cena(n, *frases):
    return {"n": n, "pontos": len(frases), "html": "".join(f'<div class="ponto">{f}</div>' for f in frases)}


def pagina(cenas):
    return PAGINA.format(cenas=json.dumps(cenas), guardado=GUARDADO)


def tela(numero, *frases, avanco="o botão #cena-depois", visiveis=1):
    return {"cena": str(numero), "visiveis": visiveis, "avanco": avanco, "frases": list(frases)}


def com(**mudancas):
    base = {"texto": "So look at this", "px": 24, "linhas": 1, "alto": 34, "janela": 177, "palavras": [4]}
    return {**base, **mudancas}


class FaixaFalsa:
    def __init__(self, cenas, com_botao=True):
        self.cenas = cenas
        self.com_botao = com_botao
        self.atual = 0
        self.keyboard = self
        self.teclas = []
        self.cliques = 0

    def evaluate(self, _js, _args):
        return [{"cena": self.cenas[self.atual]["cena"], "frases": self.cenas[self.atual]["frases"]}]

    def query_selector(self, _seletor):
        return self if self.com_botao else None

    def is_visible(self):
        return True

    def is_enabled(self):
        return True

    def click(self):
        self.cliques += 1
        self.atual = (self.atual + 1) % len(self.cenas)

    def press(self, tecla):
        self.teclas.append(tecla)

    def wait_for_timeout(self, _ms):
        return None


class MutantesDaFaixa(unittest.TestCase):
    def test_a_faixa_boa_passa(self):
        self.assertEqual(pronto_faixa.defeitos([tela(9, com()), tela(10, com())]), [])

    def test_mutante_frase_de_40_palavras_na_faixa_reprova(self):
        grande = com(texto="word " * 40, linhas=9, alto=306, palavras=[40])
        achados = pronto_faixa.defeitos([tela(9, com()), tela(10, grande)])
        self.assertEqual({a.onde for a in achados}, {"c10-f1"})
        self.assertTrue(any("40 palavras ocupa 306 px em 9 linhas" in a.detalhe for a in achados))

    def test_mutante_letra_de_23_px_reprova_e_de_24_passa(self):
        achados = pronto_faixa.defeitos([tela(9, com(px=23)), tela(10, com(px=24))])
        self.assertEqual([a.onde for a in achados], ["c9-f1"])
        self.assertIn("23 px, abaixo de 24", achados[0].detalhe)

    def test_mutante_frase_que_nao_cabe_inteira_na_janela_reprova(self):
        achados = pronto_faixa.defeitos([tela(9, com(alto=178)), tela(10, com(alto=177))])
        self.assertEqual([a.onde for a in achados], ["c9-f1"])
        self.assertIn("não cabe inteira", achados[0].detalhe)

    def test_mutante_linha_de_1_ou_de_6_palavras_reprova_e_de_2_a_5_passa(self):
        for palavras, esperado in (([1], 1), ([6], 1), ([2, 5, 3], 0)):
            achados = pronto_faixa.defeitos([tela(9, com(palavras=palavras)), tela(10, com())])
            self.assertEqual(len(achados), esperado, palavras)

    def test_mutante_avanco_que_nao_troca_a_cena_reprova_e_diz_qual(self):
        achados = pronto_faixa.defeitos([tela(9, com(), avanco="a tecla ArrowRight")])
        self.assertEqual([a.onde for a in achados], ["faixa"])
        self.assertIn("a tecla ArrowRight não troca a cena", achados[0].detalhe)

    def test_mutante_duas_cenas_visiveis_ou_cena_sem_frase_reprova(self):
        duas = pronto_faixa.defeitos([tela(9, com()), tela(10, com()), tela(11, visiveis=2)])
        vazia = pronto_faixa.defeitos([tela(9, com()), tela(10)])
        self.assertIn("cena(s) visível(is)", duas[0].detalhe)
        self.assertEqual([a.onde for a in vazia], ["c10"])

    def test_percorrer_clica_o_botao_de_cena_ate_a_cena_repetir(self):
        falsa = FaixaFalsa([{"cena": "9", "frases": []}, {"cena": "10", "frases": []}])
        telas = pronto_faixa.percorrer(falsa)
        self.assertEqual([t["cena"] for t in telas], ["9", "10"])
        self.assertEqual((falsa.cliques, falsa.teclas), (2, []))
        self.assertEqual(pronto_faixa.cenas_da_faixa(telas), {9, 10})

    def test_mutante_sem_o_botao_a_tecla_nao_troca_a_cena(self):
        falsa = FaixaFalsa([{"cena": "9", "frases": []}, {"cena": "10", "frases": []}], com_botao=False)
        telas = pronto_faixa.percorrer(falsa)
        self.assertEqual(falsa.teclas, ["ArrowRight"])
        self.assertEqual(len(telas), 1)
        self.assertEqual(telas[0]["avanco"], "a tecla ArrowRight")


def navegador_existe():
    try:
        votar_navegador.achar_chromium()
        votar_navegador.abrir_playwright()
    except votar_navegador.AmbienteSemNavegador:
        return False
    return True


def medir_pagina(html, opcoes=pronto_faixa.OPCOES, nome="faixa.html"):
    with tempfile.TemporaryDirectory() as pasta:
        with open(os.path.join(pasta, nome), "w", encoding="utf-8") as arquivo:
            arquivo.write(html)
        with votar_navegador.endereco_da_pagina(os.path.join(pasta, nome)) as endereco:
            return pronto_faixa.medir(endereco, opcoes)


def mutante(*trocas):
    fonte = pronto_faixa.LER
    for velho, novo in trocas:
        assert velho in fonte, velho
        fonte = fonte.replace(velho, novo)
    return mock.patch.object(pronto_faixa, "LER", fonte)


CONTAGEM_ANTIGA = ("linhas: l.length,", "linhas: new Set(retangulos(f).map(r => Math.round(r.top / 4))).size,")
SEM_FILTRO_DE_MARCA_PEQUENA = ("parseFloat(getComputedStyle(pai).fontSize) < base * 0.6", "false")


@unittest.skipUnless(navegador_existe(), "sem Chromium nem Playwright neste ambiente")
class NoChromiumComAFaixaDeTeste(unittest.TestCase):
    def cenas(self, *frases_por_cena):
        return [cena(9 + n, *(frase(f) for f in frases)) for n, frases in enumerate(frases_por_cena)]

    def test_a_faixa_boa_troca_de_cena_pelo_botao_e_passa_a_720_por_200(self):
        telas = medir_pagina(pagina(self.cenas([LINHAS], [LINHAS], [LINHAS])))
        self.assertEqual(pronto_faixa.defeitos(telas), [])
        self.assertEqual(pronto_faixa.cenas_da_faixa(telas), {9, 10, 11})
        self.assertEqual({t["avanco"] for t in telas}, {"o botão [data-faixa-proxima], #cena-depois"})

    def test_mutante_sem_o_botao_a_tecla_deixa_a_faixa_parada(self):
        telas = medir_pagina(pagina(self.cenas([LINHAS], [LINHAS])), pronto_faixa.Opcoes(botao=""))
        achados = pronto_faixa.defeitos(telas)
        self.assertEqual([a.onde for a in achados], ["faixa"])
        self.assertIn("a tecla ArrowRight não troca a cena", achados[0].detalhe)

    def test_mutante_ler_a_cena_pelo_id_do_elemento_vira_rolo_e_nao_troca(self):
        with mutante(('const atributo = c.getAttribute("data-faixa-cena");', "return c.id;")):
            telas = medir_pagina(pagina(self.cenas([LINHAS], [LINHAS])))
        self.assertEqual([t["cena"] for t in telas], ["rolo"])
        self.assertEqual(pronto_faixa.cenas_da_faixa(telas), set())

    def test_a_marca_pequena_da_ligacao_nao_conta_como_linha(self):
        ligada = ["w+I'm back in VS Code", "so t+it was fine", "k+kind of a lot"]
        telas = medir_pagina(pagina([cena(9, frase(ligada), frase(["Slash codebase design"]))]))
        self.assertEqual([f["linhas"] for f in telas[0]["frases"]], [1, 1])
        with mutante(CONTAGEM_ANTIGA, SEM_FILTRO_DE_MARCA_PEQUENA):
            errada = medir_pagina(pagina([cena(9, frase(ligada), frase(["Slash codebase design"]))]))
        self.assertGreater(errada[0]["frases"][0]["linhas"], 1)

    def test_a_marca_sozinha_numa_linha_nao_conta_como_linha(self):
        sozinha = '<span style="display:block">↘ /</span>'
        html = pagina([cena(9, frase(["Slash codebase design"], sozinha))])
        self.assertEqual(medir_pagina(html)[0]["frases"][0]["linhas"], 1)
        with mutante(("so_marca(no.data) || ", "")):
            self.assertEqual(medir_pagina(html)[0]["frases"][0]["linhas"], 2)

    def test_marcas_de_pronuncia_nao_contam_como_palavras(self):
        solta = '<span data-faixa-frase><span data-faixa-linha>one two three / ↘ (four)</span></span>'
        html = pagina([{"n": 9, "pontos": 1, "html": solta}])
        opcoes = pronto_faixa.Opcoes(cena="#rolo", frase="[data-faixa-frase]")
        self.assertEqual(medir_pagina(html, opcoes)[0]["frases"][0]["palavras"], [4])
        with mutante(('.replace(MARCAS, "").split', ".split")):
            self.assertEqual(medir_pagina(html, opcoes)[0]["frases"][0]["palavras"], [6])

    def test_mutante_frase_de_80_palavras_reprova_no_navegador(self):
        longa = [" ".join(["word"] * 5)] * 16
        telas = medir_pagina(pagina(self.cenas([LINHAS], [longa])))
        self.assertEqual({a.onde for a in pronto_faixa.defeitos(telas)}, {"c10-f1"})

    def test_o_tamanho_de_letra_guardado_vale_na_medida(self):
        pequena = medir_pagina(pagina(self.cenas([LINHAS], [LINHAS])), pronto_faixa.Opcoes(guardado={GUARDADO: {"letra": 20}}))
        grande = medir_pagina(pagina(self.cenas([LINHAS], [LINHAS])), pronto_faixa.Opcoes(guardado={GUARDADO: {"letra": 80}}))
        self.assertIn("letra de 20 px, abaixo de 24", pronto_faixa.defeitos(pequena)[0].detalhe)
        self.assertTrue(any("não cabe inteira" in a.detalhe for a in pronto_faixa.defeitos(grande)))

    def test_o_comando_le_a_faixa_pela_pasta(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()) as saida:
            with open(os.path.join(pasta, "index.html"), "w", encoding="utf-8") as arquivo:
                arquivo.write(pagina(self.cenas([LINHAS], [LINHAS])))
            mapa = os.path.join(pasta, "mapa_fala.json")
            with open(mapa, "w", encoding="utf-8") as arquivo:
                arquivo.write('[{"cena": 9, "titulo": "Run", "pontos": []}, {"cena": 10, "titulo": "Go", "pontos": []}]')
            codigo = pronto.main([mapa, "--faixa", pasta, "--cenas", "9-10"])
        self.assertIn("faixa: [9, 10]", saida.getvalue())
        self.assertEqual(codigo, 0)

    def test_o_comando_abre_a_faixa_e_nao_o_kit_quando_a_pasta_tem_os_dois(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()) as saida:
            for nome, html in (("faixa.html", pagina(self.cenas([LINHAS], [LINHAS]))), ("index.html", "<!doctype html><title>kit</title>")):
                with open(os.path.join(pasta, nome), "w", encoding="utf-8") as arquivo:
                    arquivo.write(html)
            mapa = os.path.join(pasta, "mapa_fala.json")
            with open(mapa, "w", encoding="utf-8") as arquivo:
                arquivo.write('[{"cena": 9, "titulo": "Run", "pontos": []}, {"cena": 10, "titulo": "Go", "pontos": []}]')
            codigo = pronto.main([mapa, "--faixa", pasta, "--cenas", "9-10"])
        self.assertIn("faixa: [9, 10]", saida.getvalue())
        self.assertEqual(codigo, 0)

    def test_a_altura_da_janela_e_a_da_janela_da_faixa_e_nao_a_da_tela(self):
        janela = medir_pagina(pagina(self.cenas([LINHAS], [LINHAS])))[0]["frases"][0]["janela"]
        self.assertLess(janela, VIEWPORT_ALTURA)
        self.assertGreater(janela, VIEWPORT_ALTURA - 60)

    def test_duas_cenas_visiveis_param_a_medida_sem_olhar_so_a_primeira(self):
        dupla = '<div data-faixa-cena="9"><span class="frase">a b c</span></div><div data-faixa-cena="10"><span class="frase">d e f</span></div>'
        telas = medir_pagina(f"<!doctype html><body>{dupla}</body>")
        self.assertEqual([(t["cena"], t["visiveis"]) for t in telas], [("9", 2)])

    def test_a_pagina_e_aberta_com_a_consulta_da_janela(self):
        html = pagina(self.cenas([LINHAS], [LINHAS])).replace("mostrar();\n</script>", "if (!/janela=1/.test(location.search)) rolo.style.fontSize = '14px';\nmostrar();\n</script>")
        self.assertEqual(medir_pagina(html)[0]["frases"][0]["px"], 24)
        with mock.patch.object(pronto_faixa, "com_consulta", lambda endereco: endereco):
            self.assertEqual(medir_pagina(html)[0]["frases"][0]["px"], 14)

    def test_a_palavra_com_espaco_dentro_do_p_conta_uma_so(self):
        solta = '<span data-faixa-frase><span data-faixa-linha><span class="p">New York</span> <span class="p">is</span></span></span>'
        html = pagina([{"n": 9, "pontos": 1, "html": solta}])
        opcoes = pronto_faixa.Opcoes(cena="#rolo", frase="[data-faixa-frase]")
        self.assertEqual(medir_pagina(html, opcoes)[0]["frases"][0]["palavras"], [2])
        with mutante(("if (ps.length) return ps.length;", "")):
            self.assertEqual(medir_pagina(html, opcoes)[0]["frases"][0]["palavras"], [3])


def faixa_real_igual_ao_ramo():
    caminho = os.path.join(REAL, "faixa.js")
    if not os.path.isfile(caminho):
        return False
    pedido = subprocess.run(["git", "show", f"{RAMO_REAL}:{CAMINHO_REAL}"], capture_output=True, check=False)
    return pedido.returncode == 0 and pedido.stdout == open(caminho, "rb").read()


@unittest.skipUnless(navegador_existe() and faixa_real_igual_ao_ramo(), f"sem Chromium ou sem a faixa de {RAMO_REAL} montada em {REAL}")
class NaFaixaRealDeKitFaixa2(unittest.TestCase):
    ENDERECO = os.path.join(REAL, "faixa.html")

    def medir(self, opcoes=pronto_faixa.OPCOES):
        with votar_navegador.endereco_da_pagina(self.ENDERECO) as endereco:
            return pronto_faixa.medir(endereco, opcoes)

    def test_a_troca_de_cena_pelo_botao_e_vista_e_a_faixa_real_passa(self):
        telas = self.medir()
        self.assertEqual([t["cena"] for t in telas], ["9", "10", "11", "12"])
        self.assertEqual(pronto_faixa.cenas_da_faixa(telas), {9, 10, 11, 12})
        self.assertEqual(pronto_faixa.defeitos(telas), [])

    def test_mutante_a_tecla_no_lugar_do_botao_nao_troca_a_cena_da_faixa_real(self):
        achados = pronto_faixa.defeitos(self.medir(pronto_faixa.Opcoes(botao="")))
        self.assertEqual([a.detalhe for a in achados if a.onde == "faixa"], ["a tecla ArrowRight não troca a cena: a faixa ficou na mesma cena"])

    def test_as_cinco_de_oito_frases_da_cena_9_contam_as_linhas_certas(self):
        telas = self.medir()
        self.assertEqual([f["linhas"] for f in telas[0]["frases"]], [2, 3, 1, 3, 1, 2, 2, 1])
        with mutante(CONTAGEM_ANTIGA, SEM_FILTRO_DE_MARCA_PEQUENA):
            errada = self.medir()
        self.assertEqual([f["linhas"] for f in errada[0]["frases"]], [3, 3, 1, 4, 1, 3, 3, 2])

    def test_a_letra_guardada_abaixo_de_24_px_ou_grande_demais_reprova(self):
        chave = "kit-bloco-d-faixa"
        pequena = pronto_faixa.defeitos(self.medir(pronto_faixa.Opcoes(guardado={chave: {"letra": 20}})))
        grande = pronto_faixa.defeitos(self.medir(pronto_faixa.Opcoes(guardado={chave: {"letra": 44}})))
        self.assertTrue(pequena and all("letra de 20 px" in a.detalhe for a in pequena))
        self.assertTrue(any("não cabe inteira" in a.detalhe for a in grande))

    def test_o_comando_com_a_pasta_da_faixa_real_abre_a_faixa_e_passa(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()) as saida:
            mapa = os.path.join(pasta, "mapa_fala.json")
            with open(mapa, "w", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps([{"cena": n, "titulo": "t", "pontos": []} for n in (9, 10, 11, 12)]))
            codigo = pronto.main([mapa, "--faixa", REAL, "--cenas", "9-12"])
        self.assertIn("faixa: [9, 10, 11, 12]", saida.getvalue())
        self.assertNotIn("nenhuma cena visível", saida.getvalue())
        self.assertEqual(codigo, 0)


if __name__ == "__main__":
    unittest.main()
