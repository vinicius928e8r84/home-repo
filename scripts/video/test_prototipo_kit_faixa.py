import importlib.util
import re
import unittest

if not importlib.util.find_spec("PIL"):
    raise unittest.SkipTest("sem PIL, o kit não é montado")

from scripts.video.prototipo_kit import montar
from scripts.video.test_prototipo_kit import cena_do_kit, cena_modelo

KIT = montar.ler_kit(montar.AQUI / "bloco_d.json")


class TestFaixaFlutuante(unittest.TestCase):
    def web(self, nome):
        return (montar.AQUI / "web" / nome).read_text("utf-8")

    def test_o_primeiro_botao_abre_a_janela_flutuante_de_720_por_200(self):
        pagina, codigo = self.web("faixa.html"), self.web("faixa.js")
        self.assertLess(pagina.index('id="abrir"'), pagina.index('id="faixa"'))
        self.assertIn('id="abrir" class="grande" autofocus>Open the floating strip<', pagina)
        self.assertIn("Without it: plain small window", pagina)
        self.assertIn("JANELA = { larg: 720, alt: 200,", codigo)
        self.assertIn("documentPictureInPicture.requestWindow({ width: e.larg, height: e.alt })", codigo)
        self.assertIn('fora("abrir").addEventListener("click", abrir)', codigo)

    def test_sem_a_janela_flutuante_o_lancador_manda_abrir_no_chrome(self):
        codigo = self.web("faixa.js")
        self.assertIn('/OPR\\//.test(ua) ? "Opera GX" :', codigo)
        self.assertIn('erro(nome + " can\'t do this. Open this page in Chrome.", elo)', codigo)
        self.assertIn('no("button", "copiar", "Copy the link")', codigo)
        self.assertIn("exemplos();\n    semFlutuante();", codigo)
        self.assertIn("Use Chrome (Edge works too). Opera GX can't float it.", self.web("faixa.html"))

    def test_lembra_tamanho_letra_fundo_e_marcas(self):
        codigo = self.web("faixa.js")
        self.assertIn("{ auto: e.auto, ppm: e.ppm, letra: e.letra, escura: e.escura, prosodia: e.prosodia, larg: e.larg, alt: e.alt }", codigo)
        self.assertIn("LETRA = { min: 14, max: 44, passo: 2, padrao: 24 }", codigo)
        for botao in ("letra-menos", "letra-mais", "fundo", "prosodia"):
            self.assertIn(f'id="{botao}"', self.web("faixa.html"))

    def test_as_outras_frases_ficam_legiveis_e_o_fundo_escuro_existe(self):
        folha = self.web("faixa.css")
        opacidades = dict(re.findall(r"^\.frase(\.\w+)? \{ opacity: ([.\d]+);", folha, re.MULTILINE))
        self.assertEqual(opacidades, {"": ".6", ".passou": ".45", ".agora": "1"})
        self.assertIn(".faixa.escura { --papel: #14130f;", folha)

    def test_so_a_fala_ligada_aparece_sem_o_botao_das_marcas(self):
        folha = self.web("faixa.css")
        self.assertIn(".faixa .ton::after, .faixa .trava::after, .faixa .seta, .faixa .pausa,", folha)
        self.assertIn(".faixa.prosodia .ton::after,", folha)
        self.assertNotIn(".faixa .elo { display: none", folha)
        self.assertNotIn(".faixa .some { display: none", folha)
        self.assertIn("prosodia: guardado.prosodia === true,", self.web("faixa.js"))

    def test_a_faixa_e_o_lancador_estao_em_ingles(self):
        for nome in ("faixa.html", "faixa.js"):
            texto = re.sub(r"<title[^>]*>|</title>", "", self.web(nome))
            self.assertEqual(re.findall(r"[^<>\n\"]*[ãõçáéíóúâêôà][^<>\n\"]*", texto), [], nome)
        self.assertIn('<html lang="en"', self.web("faixa.html"))
        for cena in KIT["cenas"]:
            self.assertIsNone(re.search(r"[ãõçáéíúâêôà]", cena["entre"]), cena["cena"])

    def test_o_lancador_diz_onde_fica_cada_coisa_nos_dois_monitores(self):
        pagina = self.web("faixa.html")
        for frase in (
            "<b>Monitor 1</b> · only what you record: the map (scenes 11, 12) or VS Code (scenes 9, 10). The strip floats over it, right under the phone.",
            "<b>Monitor 2</b> · everything else: OBS preview on top to see yourself, the practice page below, and a tab with the speech map.",
            "<b>OBS records only the browser window with the map</b> (or the VS Code window), so the strip is not in the video.",
        ):
            self.assertIn(frase, pagina)


class TestOQueCobrirNaPassadaLivre(unittest.TestCase):
    def web(self, nome):
        return (montar.AQUI / "web" / nome).read_text("utf-8")

    def cena(self, itens):
        cena = cena_do_kit()
        cena["cobrir"] = itens
        return cena

    def item(self, n, ponto="c9-p1", texto="Back on the repo"):
        return {"id": f"c9-k{n}", "ponto": ponto, "texto": texto}

    def test_cada_cena_do_bloco_tem_de_3_a_6_itens_e_todo_ponto_tem_um(self):
        for cena in KIT["cenas"]:
            itens = montar.cobrir_da_cena(cena)
            self.assertTrue(3 <= len(itens) <= 6, cena["cena"])
            self.assertEqual({q for i in itens for q in montar.listar(i["ponto"])}, {p["id"] for p in cena["pontos"]}, cena["cena"])
            self.assertTrue(all(i["id"].startswith(f"c{cena['cena']}-k") for i in itens), cena["cena"])

    def test_lista_curta_longa_ou_ausente_e_recusada(self):
        for quantos in (0, 2, 7):
            with self.assertRaisesRegex(montar.KitInvalido, f"tem {quantos} itens; são de 3 a 6"):
                montar.cobrir_da_cena(self.cena([self.item(n) for n in range(quantos)]))
        sem = cena_do_kit()
        del sem["cobrir"]
        with self.assertRaisesRegex(montar.KitInvalido, "tem 0 itens"):
            montar.cena_do_kit(sem, cena_modelo(), ([], {}), None)

    def test_item_de_outro_ponto_repetido_ou_comprido_e_recusado(self):
        tres = [self.item(n) for n in range(3)]
        with self.assertRaisesRegex(montar.KitInvalido, "c9-k2: o ponto 'c9-p7' não é desta cena"):
            montar.cobrir_da_cena(self.cena(tres[:2] + [self.item(2, ponto="c9-p7")]))
        with self.assertRaisesRegex(montar.KitInvalido, "id repetido"):
            montar.cobrir_da_cena(self.cena(tres[:2] + [self.item(1)]))
        with self.assertRaisesRegex(montar.KitInvalido, "c9-k2: o texto tem 49 letras; cabe na faixa com até 48"):
            montar.cobrir_da_cena(self.cena(tres[:2] + [self.item(2, texto="x" * 49)]))

    def test_um_item_pode_cobrir_dois_pontos(self):
        cena = self.cena([self.item(n) for n in range(2)] + [self.item(2, ponto=["c9-p1", "c9-p2"])])
        cena["pontos"].append({**cena["pontos"][0], "id": "c9-p2"})
        self.assertEqual(montar.cobrir_da_cena(cena)[2]["ponto"], ["c9-p1", "c9-p2"])
        cena["cobrir"][2]["ponto"] = ["c9-p1", "c9-p7"]
        with self.assertRaisesRegex(montar.KitInvalido, "c9-k2: o ponto 'c9-p7' não é desta cena"):
            montar.cobrir_da_cena(cena)

    def test_ponto_sem_item_e_recusado(self):
        cena = self.cena([self.item(n) for n in range(3)])
        cena["pontos"].append({**cena["pontos"][0], "id": "c9-p2"})
        with self.assertRaisesRegex(montar.KitInvalido, "cena 9: nenhum item do que cobrir vem de c9-p2"):
            montar.cobrir_da_cena(cena)

    def test_a_passada_livre_mostra_a_lista_e_no_fim_ele_marca(self):
        faixa, lista, pagina = self.web("faixa.js"), self.web("cobrir.js"), self.web("faixa.html")
        self.assertLess(pagina.index('src="cobrir.js"'), pagina.index('src="faixa.js"'))
        self.assertIn('Click when you finish. Cover these:"', faixa)
        self.assertIn("passos[0].no.append(C.ver(document, c.cobrir));", faixa)
        self.assertIn('"Tick what you covered."', faixa)
        self.assertIn("passos[1].no.append(C.marcar(document, c.cobrir),", faixa)
        self.assertIn("if (e.rodando) {\n        parar();\n        irPara(1, true);", faixa)
        self.assertIn('b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true"));', lista)
        self.assertIn('return "All " + total + " covered: this pass is done.";', lista)
        self.assertIn("font-size: clamp(11px, .8em, 15px)", self.web("faixa.css"))
        self.assertIn(".ponto.aviso.so:not(.agora) { display: none; }", self.web("faixa.css"))


if __name__ == "__main__":
    unittest.main()
