import tempfile
import unittest
from pathlib import Path

from scripts.video.revisar import entrada, notas, notas_md

PALAVRAS = [
    {"w": "you", "s": 66.0, "e": 66.2},
    {"w": "heard", "s": 66.2, "e": 66.4},
    {"w": "Software", "s": 66.5, "e": 66.9},
    {"w": "Factory.", "s": 66.9, "e": 67.5},
    {"w": "The", "s": 67.89, "e": 68.4},
    {"w": "three", "s": 68.5, "e": 68.7},
    {"w": "completely", "s": 68.7, "e": 69.2},
    {"w": "wrong.", "s": 69.2, "e": 69.57},
    {"w": "The", "s": 70.0, "e": 70.3},
    {"w": "first", "s": 70.3, "e": 70.5},
    {"w": "shallow", "s": 411.87, "e": 412.2},
    {"w": "module", "s": 412.2, "e": 412.73},
]
CENAS = [{"t": 0.0, "n": "", "nome": "Opening"}, {"t": 363.54, "n": "08", "nome": "The six steps"}]
RETORNO = """# Feedback

## Fixes, by timestamp

1. 0:18 subtitle touches the owner's camera box.
2. 1:07–1:09 "the tree, the tree completely wrong": a stumble; keep one "the tree completely wrong".
   second line of the same note.
3. End, "the six steps": many cuts.
4. Last second, "shallow modules": a mouth face.
5. Many small stumbles across the video.

- 2 (owner, later): it repeats at 1:08 too)

## Taste

6. The purple flags: try other ways.
"""


class Markdown(unittest.TestCase):
    def test_itens_com_titulo_que_da_o_tipo_e_linhas_que_continuam(self):
        itens = notas_md.itens_do_markdown(RETORNO)
        self.assertEqual([i["kind"] for i in itens], ["fix"] * 5 + ["taste"])
        self.assertIn("second line of the same note", itens[1]["text"])
        self.assertIn("(owner, later): it repeats", itens[1]["text"])

    def test_cada_nota_vai_para_a_hora_dita_a_citada_ou_o_video_inteiro(self):
        lidas = notas_md.do_markdown(RETORNO, PALAVRAS, CENAS)
        por_id = {n["id"]: n for n in lidas}
        self.assertEqual(por_id["n01"]["t"], 18)
        self.assertEqual((por_id["n02"]["t"], por_id["n02"]["end"]), (67, 69))
        self.assertEqual(por_id["n02"]["words"], {"start": 67.89, "end": 69.57, "text": "The three completely wrong."})
        self.assertEqual(por_id["n03"]["t"], 363.54)
        self.assertEqual(por_id["n04"]["t"], 411.87)
        self.assertIsNone(por_id["n05"]["t"])
        self.assertEqual(por_id["n06"]["kind"], "taste")

    def test_citacao_longe_da_hora_dita_nao_prende_palavras(self):
        nota = notas_md.nota_do_item({"numero": 1, "kind": "fix", "text": '5:00 "the three completely wrong" again'}, PALAVRAS, CENAS)
        self.assertEqual(nota["t"], 300)
        self.assertNotIn("words", nota)


class Conferir(unittest.TestCase):
    def test_aceita_a_nota_exportada_pela_pagina(self):
        exportada = [{"n": 1, "time": 12.5, "end": None, "frame": 375, "kind": "fix", "text": "too wide", "box": {"x": 0.1, "y": 0.7, "w": 0.4, "h": 0.2}, "words": None}]
        nota = notas.conferir(exportada, 100)[0]
        self.assertEqual((nota["t"], nota["box"], nota["video"]), (12.5, [0.1, 0.7, 0.4, 0.2], "new"))

    def test_recusa_dizendo_cada_erro_com_o_numero_da_nota(self):
        ruins = [
            {"t": 500, "kind": "fix", "text": "fora"},
            {"t": 1, "kind": "bug", "text": "tipo"},
            {"t": 1, "kind": "fix", "text": " "},
            {"t": 1, "kind": "fix", "text": "caixa", "box": [0.8, 0.1, 0.5, 0.1]},
            {"t": 5, "end": 2, "kind": "fix", "text": "fim antes"},
        ]
        with self.assertRaises(entrada.ErroDeRevisao) as erro:
            notas.conferir(ruins, 100)
        texto = str(erro.exception)
        for trecho in ("nota 1: o tempo t=500", "nota 2: o tipo 'bug'", "nota 3: a nota não tem texto", "nota 4: a caixa", "nota 5: o fim 2"):
            self.assertIn(trecho, texto)

    def test_recusa_id_repetido(self):
        with self.assertRaises(entrada.ErroDeRevisao):
            notas.conferir([{"id": "a", "t": 1, "kind": "fix", "text": "x"}, {"id": "a", "t": 2, "kind": "fix", "text": "y"}], 10)

    def test_ler_markdown_sem_itens_explica_o_formato(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "vazio.md"
            caminho.write_text("# nada aqui\n", encoding="utf-8")
            with self.assertRaises(entrada.ErroDeRevisao) as erro:
                notas.ler(caminho, 10)
        self.assertIn("1. 0:18 texto", str(erro.exception))


class Entrada(unittest.TestCase):
    def test_legendas_dao_cenas_numeradas_e_palavras_aproximadas(self):
        ass = (
            "[Events]\n"
            "Dialogue: 0,0:00:28.58,0:00:30.00,Cena,,0,0,0,,01 · WHAT IT IS\n"
            "Dialogue: 0,0:00:01.00,0:00:02.00,Fala960,,0,0,0,,{\\c&H38CCFA&}hello there\n"
        )
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "legendas.ass"
            caminho.write_text(ass, encoding="utf-8")
            blocos = entrada.ler_legendas(caminho)
        cenas = entrada.cenas_das_legendas(blocos)
        self.assertEqual(cenas, [{"t": 0.0, "n": "", "nome": "Opening"}, {"t": 28.58, "n": "01", "nome": "What it is"}])
        palavras = entrada.palavras_das_legendas(blocos)
        self.assertEqual([p["w"] for p in palavras], ["hello", "there"])
        self.assertEqual((palavras[0]["s"], palavras[-1]["e"]), (1.0, 2.0))

    def test_legenda_caneta_e_assinatura_do_capitulo(self):
        ass = (
            "[Events]\n"
            "Dialogue: 2,0:00:26.43,0:00:29.43,Rodape,,0,0,0,,{\\an7\\pos(68,800)}01 / What it is\n"
            "Dialogue: 1,0:00:26.43,0:00:29.43,Rodape,,0,0,0,,{\\p1}m 0 1.3 l 24 1.5\n"
            "Dialogue: 0,0:00:00.00,0:00:00.00,Fala960,,0,0,0,,{\\u1}hello{\\u0} there\n"
            "Dialogue: 0,0:00:00.00,0:00:01.00,Fala960,,0,0,0,,hello {\\u1}there{\\u0}\n"
            "Dialogue: 0,0:00:01.00,0:00:02.00,Fala960,,0,0,0,,hello {\\u1}there{\\u0}\n"
            "Dialogue: 0,0:00:03.00,0:00:04.00,Fala960,,0,0,0,,{\\u1}hello{\\u0} there\n"
        )
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "legendas.ass"
            caminho.write_text(ass, encoding="utf-8")
            blocos = entrada.ler_legendas(caminho)
        self.assertEqual(entrada.cenas_das_legendas(blocos), [{"t": 0.0, "n": "", "nome": "Opening"}, {"t": 26.43, "n": "01", "nome": "What it is"}])
        palavras = entrada.palavras_das_legendas(blocos)
        self.assertEqual([p["w"] for p in palavras], ["hello", "there", "hello", "there"])
        self.assertEqual((palavras[0]["s"], palavras[1]["e"], palavras[2]["s"]), (0.0, 2.0, 3.0))

    def test_palavras_do_conferir_ou_da_lista_curta(self):
        with tempfile.TemporaryDirectory() as pasta:
            longa = Path(pasta) / "ouvido.json"
            longa.write_text('{"palavras": [{"palavra": " b", "inicio": 2, "fim": 3}, {"palavra": "a", "inicio": 1, "fim": 2}]}', encoding="utf-8")
            curta = Path(pasta) / "curta.json"
            curta.write_text('[{"w": "a", "s": 1, "e": 2}]', encoding="utf-8")
            self.assertEqual([p["w"] for p in entrada.ler_palavras(longa)], ["a", "b"])
            self.assertEqual(entrada.ler_palavras(curta), [{"w": "a", "s": 1.0, "e": 2.0}])


if __name__ == "__main__":
    unittest.main()
