import contextlib
import io
import os
import tempfile
import unittest

from scripts.video import pronto, pronto_cola, votar_navegador

CURTA = "So look at this, do you see it?"
QUARENTA = " ".join(["word"] * 40)
PAGINA = """<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;font-family:sans-serif}} section{{display:none;padding:40px}} section.on{{display:block}}
p{{font-size:{px}px;line-height:1.3;margin:0 0 20px}}
</style></head><body>{cenas}<script>
const cenas=[...document.querySelectorAll('section')];let i=0;cenas[0].classList.add('on');
document.addEventListener('keydown',e=>{{if(e.key==='{tecla}'&&i<cenas.length-1){{cenas[i].classList.remove('on');cenas[++i].classList.add('on')}}}});
</script></body></html>"""


def pagina(frases_por_cena, px=48, tecla="ArrowRight"):
    cenas = "".join(
        f'<section data-cola-cena="{9 + n}">' + "".join(f'<p data-cola-frase>{f}</p>' for f in frases) + "</section>"
        for n, frases in enumerate(frases_por_cena)
    )
    return PAGINA.format(px=px, cenas=cenas, tecla=tecla)


def tela(cena, *frases, linhas=1, px=48, visiveis=1):
    return {"cena": str(cena), "visiveis": visiveis, "frases": [{"texto": f, "px": px, "linhas": linhas} for f in frases]}


class PaginaFalsa:
    def __init__(self, cenas):
        self.cenas = cenas
        self.atual = 0
        self.keyboard = self
        self.teclas = []

    def evaluate(self, _js, _args):
        return [{"cena": self.cenas[self.atual]["cena"], "frases": self.cenas[self.atual]["frases"]}]

    def press(self, tecla):
        self.teclas.append(tecla)
        self.atual = min(self.atual + 1, len(self.cenas) - 1)

    def wait_for_timeout(self, _ms):
        return None


class MutantesDaCola(unittest.TestCase):
    def test_a_cola_boa_passa(self):
        self.assertEqual(pronto_cola.defeitos([tela(9, CURTA), tela(10, CURTA)]), [])

    def test_mutante_frase_de_40_palavras_na_cola_reprova(self):
        achados = pronto_cola.defeitos([tela(9, CURTA), tela(10, QUARENTA, linhas=4)])
        self.assertEqual([a.onde for a in achados], ["c10-f1"])
        self.assertIn("40 palavras ocupa 4 linhas", achados[0].detalhe)

    def test_mutante_letra_abaixo_de_40_px_reprova(self):
        achados = pronto_cola.defeitos([tela(9, CURTA, px=39), tela(10, CURTA)])
        self.assertEqual([a.onde for a in achados], ["c9-f1"])
        self.assertIn("39 px", achados[0].detalhe)

    def test_mutante_tecla_que_nao_troca_a_cena_reprova(self):
        achados = pronto_cola.defeitos([tela(9, CURTA)])
        self.assertEqual([a.onde for a in achados], ["cola"])
        self.assertIn("ArrowRight não troca a cena", achados[0].detalhe)

    def test_mutante_duas_cenas_visiveis_ou_cena_sem_frase_reprova(self):
        duas = pronto_cola.defeitos([tela(9, CURTA), tela(10, CURTA), tela(11, visiveis=2)])
        vazia = pronto_cola.defeitos([tela(9, CURTA), tela(10)])
        self.assertIn("cena(s) visível(is)", duas[0].detalhe)
        self.assertEqual([a.onde for a in vazia], ["c10"])

    def test_percorrer_aperta_a_tecla_ate_a_cena_repetir(self):
        falsa = PaginaFalsa([{"cena": "9", "frases": []}, {"cena": "10", "frases": []}])
        telas = pronto_cola.percorrer(falsa, "Space")
        self.assertEqual([t["cena"] for t in telas], ["9", "10"])
        self.assertEqual(falsa.teclas, ["Space", "Space"])
        self.assertEqual(pronto_cola.cenas_da_cola(telas), {9, 10})


def navegador_existe():
    try:
        votar_navegador.achar_chromium()
        votar_navegador.abrir_playwright()
    except votar_navegador.AmbienteSemNavegador:
        return False
    return True


@unittest.skipUnless(navegador_existe(), "sem Chromium nem Playwright neste ambiente")
class NoChromiumDeVerdade(unittest.TestCase):
    def medir(self, **opcoes):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "cola.html")
            tecla = opcoes.get("tecla", "ArrowRight")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                arquivo.write(pagina(opcoes.get("cenas", [[CURTA], [CURTA]]), opcoes.get("px", 48), tecla))
            with votar_navegador.endereco_da_pagina(caminho) as endereco:
                telas = pronto_cola.medir(endereco)
        return telas, pronto_cola.defeitos(telas)

    def test_a_cola_boa_passa_a_1920_por_1080(self):
        telas, achados = self.medir()
        self.assertEqual(achados, [])
        self.assertEqual(pronto_cola.cenas_da_cola(telas), {9, 10})

    def test_mutante_frase_de_40_palavras_reprova_no_navegador(self):
        _telas, achados = self.medir(cenas=[[CURTA], [QUARENTA]])
        self.assertEqual([a.onde for a in achados], ["c10-f1"])

    def test_mutante_letra_de_30_px_reprova_no_navegador(self):
        _telas, achados = self.medir(px=30)
        self.assertEqual({a.onde for a in achados}, {"c9-f1", "c10-f1"})

    def test_mutante_tecla_errada_deixa_a_cola_parada(self):
        _telas, achados = self.medir(tecla="PageDown")
        self.assertEqual([a.onde for a in achados], ["cola"])

    def test_seletores_trocados_leem_uma_pagina_sem_os_atributos_da_cola(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "faixa.html")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                arquivo.write('<body style="font-size:48px"><div id="rolo"><p class="frase">One. Two.</p></div></body>')
            with votar_navegador.endereco_da_pagina(caminho) as endereco:
                telas = pronto_cola.medir(endereco, "ArrowRight", ("#rolo", ".frase"))
        self.assertEqual([t["cena"] for t in telas], ["rolo"])
        self.assertEqual(telas[0]["frases"][0]["px"], 48)
        self.assertEqual(telas[0]["frases"][0]["linhas"], 1)

    def test_o_comando_le_a_cola_pela_pasta(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()) as saida:
            with open(os.path.join(pasta, "index.html"), "w", encoding="utf-8") as arquivo:
                arquivo.write(pagina([[CURTA], [CURTA]]))
            mapa = os.path.join(pasta, "mapa_fala.json")
            with open(mapa, "w", encoding="utf-8") as arquivo:
                arquivo.write('[{"cena": 9, "titulo": "Run", "pontos": []}, {"cena": 10, "titulo": "Go", "pontos": []}]')
            codigo = pronto.main([mapa, "--cola", pasta, "--cenas", "9-10"])
        self.assertIn("cola: [9, 10]", saida.getvalue())
        self.assertEqual(codigo, 0)


if __name__ == "__main__":
    unittest.main()
