import base64
import math
import struct
import tempfile
import unittest
from pathlib import Path

from scripts.video.mapa import desenho, formas

ESTILO = {
    "letra_px": {"s": 18, "m": 24},
    "rotulo_px": {"s": 10, "m": 20},
    "traco_px": {"s": 2.0, "m": 3.5},
    "traco_do_contorno": 1.0,
    "largura_estimada": 0.5,
    "fundo": {"rgb": [12, 12, 12]},
    "recheios": {"violet": [52, 41, 56]},
}


def forma(tipo, props=None, x=0, y=0, **resto):
    return {"typeName": "shape", "type": tipo, "x": x, "y": y, "parentId": "page:a", "props": props or {}, **resto}


def escrito(texto, **props):
    return forma("text", {"richText": {"content": [{"content": [{"text": texto}]}]}, "size": "m", **props})


def trecho(pontos):
    bruto = struct.pack("<ff", *pontos[0])
    for (x0, y0), (x1, y1) in zip(pontos, pontos[1:]):
        bruto += struct.pack("<ee", x1 - x0, y1 - y0)
    return {"path": base64.b64encode(bruto).decode()}


def contorno(pontos, **props):
    return forma("draw", {"segments": [{"points": [{"x": x, "y": y} for x, y in pontos]}], "isClosed": True, **props})


RETANGULO = [(0, 0), (40, 0), (40, 20), (0, 20), (0, 0)]


class MutantesDoLeitor(unittest.TestCase):
    def test_mutante_selecao_de_formas_quadros_e_soltas(self):
        quadro = {"typeName": "page", "id": "page:a"}
        moldura = forma("frame")
        solta = {**forma("geo"), "parentId": "page:z"}
        dentro = forma("geo")
        ancora = forma("geo", meta={"papel": "ancora"})
        doc = {"records": [quadro, moldura, solta, dentro, ancora, {"typeName": "binding"}]}
        self.assertEqual(formas.todas(doc), [moldura, solta, dentro, ancora])
        self.assertTrue(formas.ancora(ancora))
        self.assertFalse(formas.ancora(dentro))
        self.assertFalse(formas.ancora(forma("geo", meta={"papel": "titulo"})))
        self.assertEqual(formas.soltas(dict(doc, records=doc["records"] + [{**ancora, "parentId": "page:z"}])), [solta])
        self.assertEqual(formas.todas({}), [])
        self.assertEqual(formas.molduras(doc), [moldura])
        self.assertEqual(formas.quadros(doc), [quadro])
        self.assertEqual(formas.pecas(doc), [solta, dentro])
        self.assertEqual(formas.pecas(doc, quadro), [dentro])
        self.assertEqual(formas.soltas(doc), [solta])

    def test_mutante_leitura_do_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "a.tldr"
            caminho.write_text('{"records": [{"id": "á"}]}', encoding="utf-8")
            self.assertEqual(formas.ler(caminho), {"records": [{"id": "á"}]})

    def test_mutante_texto_e_nome_da_peca(self):
        duas = forma("text", {"richText": {"content": [{"content": [{"text": "ab"}, {"text": "c"}]}, {"content": [{"text": "d"}]}, {}]}})
        self.assertEqual(formas.texto(duas), "abc d")
        self.assertEqual(formas.texto(forma("geo", {"text": "  velho "})), "velho")
        self.assertEqual(formas.texto(forma("geo", {"richText": None})), "")
        self.assertEqual(formas.texto(forma("geo", {"richText": {"content": None}})), "")
        self.assertEqual(formas.nome(escrito("cron job")), "'cron job'")
        self.assertEqual(formas.nome(forma("geo", {}, x=10.6, y=20.4)), "geo em (11, 20)")

    def test_mutante_pontos_do_trecho(self):
        self.assertEqual(formas.pontos_do_trecho({"points": [{"x": 1, "y": 2}, {"x": 3, "y": 4}]}), [(1, 2), (3, 4)])
        self.assertEqual(formas.pontos_do_trecho({"points": None}), [])
        self.assertEqual(formas.pontos_do_trecho({}), [])
        achados = formas.pontos_do_trecho(trecho([(10, 20), (13, 18), (13.5, 25)]))
        self.assertEqual(achados, [(10, 20), (13, 18), (13.5, 25)])

    def test_mutante_pontos_da_forma(self):
        desenhada = forma("draw", {"segments": [{"points": [{"x": 1, "y": 2}]}, trecho([(3, 4), (5, 6)])]})
        self.assertEqual(formas.pontos(desenhada), [(1, 2), (3, 4), (5, 6)])
        esticada = forma("draw", {"segments": [{"points": [{"x": 1, "y": 2}]}], "scaleX": 3, "scaleY": 5})
        self.assertEqual(formas.pontos(esticada), [(3, 10)])
        self.assertEqual(formas.pontos(forma("draw", {"segments": None})), [])
        seta = forma("arrow", {"start": {"x": 1, "y": 2}, "end": {"x": 7, "y": 8}})
        self.assertEqual(formas.pontos(seta), [(1, 2), (7, 8)])
        linha = forma("line", {"points": {"a": {"x": 1, "y": 2}, "b": {"x": 5, "y": 6}}})
        self.assertEqual(formas.pontos(linha), [(1, 2), (5, 6)])
        self.assertEqual(formas.pontos(forma("line", {"points": None})), [])
        self.assertEqual(formas.pontos(forma("geo", {"points": {"a": {"x": 1, "y": 2}}})), [])

    def test_mutante_letra_e_traco_em_px(self):
        self.assertEqual(formas.letra_px(escrito("a"), ESTILO), 24)
        self.assertEqual(formas.letra_px(escrito("a", scale=1.5), ESTILO), 36)
        self.assertEqual(formas.letra_px(escrito("a", size="m"), ESTILO), 24)
        self.assertIsNone(formas.letra_px(escrito("a", size="xl"), ESTILO))
        self.assertIsNone(formas.letra_px(escrito(""), ESTILO))
        rotulo = forma("geo", {"text": "oi", "size": "m"})
        self.assertEqual(formas.letra_px(rotulo, ESTILO), 20)
        rotulo["props"]["scale"] = 2
        self.assertEqual(formas.letra_px(rotulo, ESTILO), 40)
        self.assertEqual(formas.traco_px(forma("geo", {"size": "s"}), ESTILO), 2.0)
        self.assertEqual(formas.traco_px(forma("geo", {"size": "m", "scale": 2}), ESTILO), 7.0)
        self.assertEqual(formas.traco_px(forma("draw", {"size": "s"}), ESTILO), 3.0)
        self.assertEqual(formas.traco_px(forma("draw", {"size": "s", "scale": 2}), ESTILO), 6.0)
        self.assertIsNone(formas.traco_px(escrito("a"), ESTILO))
        self.assertIsNone(formas.traco_px(forma("geo", {"size": "xl"}), ESTILO))

    def test_mutante_caixa_do_texto(self):
        self.assertEqual(formas.caixa_do_texto(escrito("abcd"), ESTILO), (48.0, 32.0))
        self.assertEqual(formas.caixa_do_texto(escrito("abcd", autoSize=True), ESTILO), (48.0, 32.0))
        self.assertEqual(formas.caixa_do_texto(escrito(""), ESTILO), (0, 0))
        medida = {**escrito("abcd"), "meta": {"caixa": [7, 9]}}
        self.assertEqual(formas.caixa_do_texto(medida, ESTILO), (7, 9))
        self.assertEqual(formas.caixa_do_texto({**escrito("abcd"), "meta": {}}, ESTILO), (48.0, 32.0))
        larga = escrito("abcd", autoSize=False, w=100)
        self.assertEqual(formas.caixa_do_texto(larga, ESTILO), (100, 32.0))
        escalada = escrito("abcd", autoSize=False, w=10, scale=2)
        self.assertEqual(formas.caixa_do_texto(escalada, ESTILO), (20, 64.0 * 5))
        estreita = escrito("abcdefgh", autoSize=False, w=48)
        self.assertEqual(formas.caixa_do_texto(estreita, ESTILO), (48, 32.0 * 2))
        nula = escrito("abcd", autoSize=False, w=0)
        self.assertEqual(formas.caixa_do_texto(nula, ESTILO), (0, 32.0 * 48))
        unitaria = escrito("abcd", autoSize=False, w=1)
        self.assertEqual(formas.caixa_do_texto(unitaria, ESTILO), (1, 32.0 * 48))
        vazia = escrito("", autoSize=False, w=50)
        self.assertEqual(formas.caixa_do_texto(vazia, ESTILO), (50, 0.0))
        self.assertEqual(formas.caixa_do_texto(escrito("", autoSize=False, w=50, size="s"), ESTILO), (50, 0.0))

    def test_mutante_caixa_da_peca(self):
        self.assertEqual(formas.caixa(escrito("abcd", x=0), ESTILO), (0, 0, 48.0, 32.0))
        deslocada = {**escrito("abcd"), "x": 5, "y": 6}
        self.assertEqual(formas.caixa(deslocada, ESTILO), (5, 6, 48.0, 32.0))
        self.assertEqual(formas.caixa(forma("geo", {"w": 30, "h": 10}, x=1, y=2), ESTILO), (1, 2, 30, 10))
        self.assertEqual(formas.caixa(forma("geo", {}, x=1, y=2), ESTILO), (1, 2, 0, 0))
        self.assertEqual(formas.caixa(forma("geo", {"w": 30}, x=1, y=2), ESTILO), (1, 2, 30, 0))
        self.assertEqual(formas.caixa(forma("geo", {"h": 10}, x=1, y=2), ESTILO), (1, 2, 0, 10))
        seta = forma("arrow", {"start": {"x": 5, "y": 7}, "end": {"x": 15, "y": 12}}, x=100, y=200)
        self.assertEqual(formas.caixa(seta, ESTILO), (105, 207, 10, 5))
        volta = forma("arrow", {"start": {"x": 15, "y": 12}, "end": {"x": 5, "y": 7}}, x=100, y=200)
        self.assertEqual(formas.caixa(volta, ESTILO), (105, 207, 10, 5))

    def test_mutante_forma_fechada(self):
        self.assertTrue(formas.fechada(forma("geo", {})))
        self.assertTrue(formas.fechada(forma("geo", {"geo": "rectangle"})))
        self.assertFalse(formas.fechada(forma("geo", {"geo": "ellipse"})))
        self.assertTrue(formas.fechada(forma("draw", {"isClosed": True})))
        self.assertFalse(formas.fechada(forma("draw", {"isClosed": False})))
        self.assertFalse(formas.fechada(forma("draw", {})))
        self.assertFalse(formas.fechada(forma("line", {"isClosed": True})))
        self.assertFalse(formas.fechada(forma("arrow", {})))

    def test_mutante_raio_do_canto(self):
        pontos = desenho.pontos_do_contorno(120, 56, 0.27 * 56)
        arredondada = contorno(pontos)
        self.assertAlmostEqual(formas.raio(arredondada, ESTILO), 0.27, places=2)
        quadrada = contorno(RETANGULO)
        self.assertAlmostEqual(formas.raio(quadrada, ESTILO), 0.0, places=6)
        invertida = contorno(RETANGULO[::-1])
        self.assertAlmostEqual(formas.raio(invertida, ESTILO), 0.0, places=6)
        invertida = contorno(pontos[::-1])
        self.assertAlmostEqual(formas.raio(invertida, ESTILO), 0.27, places=2)
        aberta = contorno([(10, 5), (50, 5), (50, 25), (10, 25)])
        self.assertAlmostEqual(formas.raio(aberta, ESTILO), 0.0, places=6)
        chanfrada = contorno([(10, 5), (50, 5), (50, 25), (20, 25), (10, 15)])
        self.assertAlmostEqual(formas.raio(chanfrada, ESTILO), math.sqrt(50 / (4 - math.pi)) / 20, places=6)
        dobrada = contorno(RETANGULO + RETANGULO[1:])
        self.assertEqual(formas.raio(dobrada, ESTILO), 0.0)
        chata = contorno([(0, 0), (10, 0), (20, 0), (30, 0)])
        self.assertEqual(formas.raio(chata, ESTILO), 0.0)
        triangulo = contorno([(0, 0), (40, 0), (0, 20)])
        self.assertAlmostEqual(formas.raio(triangulo, ESTILO), math.sqrt(400 / (4 - math.pi)) / 20, places=6)
        self.assertEqual(formas.raio(contorno([(0, 0), (40, 20)]), ESTILO), 0.0)
        tres_pontos_em_linha = forma("line", {"points": {"a": {"x": 0, "y": 0}, "b": {"x": 40, "y": 5}, "c": {"x": 0, "y": 20}}})
        self.assertEqual(formas.raio(tres_pontos_em_linha, ESTILO), 0.0)
        self.assertEqual(formas.raio(forma("geo", {"w": 40, "h": 20}), ESTILO), 0.0)

    def test_mutante_luz_e_contraste(self):
        self.assertAlmostEqual(formas.luz((0, 0, 0)), 0.0, places=9)
        self.assertAlmostEqual(formas.luz((255, 255, 255)), 1.0, places=9)
        self.assertAlmostEqual(formas.luz((10, 10, 10)), 10 / 255 / 12.92, places=9)
        limiar = 0.03928 * 255
        self.assertAlmostEqual(formas.luz((limiar, limiar, limiar)), 0.03928 / 12.92, places=9)
        self.assertAlmostEqual(formas.luz((128, 128, 128)), 0.21586050011389923, places=9)
        self.assertAlmostEqual(formas.luz((255, 0, 0)), 0.2126, places=9)
        self.assertAlmostEqual(formas.luz((0, 255, 0)), 0.7152, places=9)
        self.assertAlmostEqual(formas.luz((0, 0, 255)), 0.0722, places=9)
        self.assertAlmostEqual(formas.contraste((0, 0, 0), (255, 255, 255)), 21.0, places=6)
        self.assertAlmostEqual(formas.contraste((255, 255, 255), (0, 0, 0)), 21.0, places=6)
        self.assertAlmostEqual(formas.contraste((9, 9, 9), (9, 9, 9)), 1.0, places=9)

    def test_mutante_recheio_e_cor_atras_do_texto(self):
        solida = forma("geo", {"fill": "solid", "color": "violet", "w": 100, "h": 50}, x=10, y=20)
        self.assertEqual(formas.recheio(solida, ESTILO), [52, 41, 56])
        self.assertIsNone(formas.recheio(forma("geo", {"fill": "none", "color": "violet"}), ESTILO))
        self.assertIsNone(formas.recheio(forma("geo", {"color": "violet"}), ESTILO))
        self.assertIsNone(formas.recheio(forma("geo", {"fill": "solid", "color": "red"}), ESTILO))
        self.assertEqual(formas.atras(solida, [], ESTILO), [52, 41, 56])
        self.assertEqual(formas.atras(forma("geo", {}), [], ESTILO), [12, 12, 12])
        for x, y, em_cima in ((6, 16, True), (6, 66, True), (106, 16, True), (106, 66, True), (5, 30, False), (107, 30, False),
                              (30, 15, False), (30, 67, False), (50, 40, True)):
            texto = {**escrito("a"), "x": x, "y": y}
            self.assertEqual(formas.atras(texto, [solida, texto], ESTILO), [52, 41, 56] if em_cima else [12, 12, 12], (x, y))

    def test_mutante_atras_so_de_forma_fechada_e_de_outra_peca(self):
        solida = forma("geo", {"fill": "solid", "color": "violet", "w": 100, "h": 50}, x=10, y=20)
        texto = {**escrito("a"), "x": 20, "y": 30}
        aberta = forma("geo", {"fill": "solid", "color": "violet", "w": 100, "h": 50, "geo": "ellipse"}, x=10, y=20)
        self.assertEqual(formas.atras(texto, [aberta], ESTILO), [12, 12, 12])
        self.assertEqual(formas.atras(solida, [solida], ESTILO), [52, 41, 56])
        propria = {**escrito("a"), "x": 20, "y": 30, "props": {**texto["props"], "fill": "solid", "color": "violet", "w": 100, "h": 50}}
        self.assertEqual(formas.atras(propria, [propria], ESTILO), [12, 12, 12])

    def test_mutante_cor_da_letra(self):
        self.assertEqual(formas.cor_da_letra(escrito("a", color="red")), "red")
        self.assertEqual(formas.cor_da_letra(forma("geo", {"labelColor": "blue", "color": "red"})), "blue")
        self.assertEqual(formas.cor_da_letra(forma("geo", {"color": "red"})), "black")


if __name__ == "__main__":
    unittest.main()
