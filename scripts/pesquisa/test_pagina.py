import json
import unittest
from unittest import mock

from scripts.pesquisa import coleta, pagina


def html_de(dados):
    return ("<html><meta property=\"og:title\" content=\"Meu &amp; titulo\"><script>var ytInitialData = " + json.dumps(dados) + ";</script></html>").encode()


DADOS = {"contents": {"a": [
    {"macroMarkersListItemRenderer": {"title": {"simpleText": "Intro"}, "timeDescription": {"simpleText": "0:00"}}},
    {"macroMarkersListItemRenderer": {"title": {"simpleText": "Parte 2"}, "timeDescription": {"simpleText": "1:05:09"}}},
    {"macroMarkersListItemRenderer": {"title": {"simpleText": "Intro"}, "timeDescription": {"simpleText": "0:00"}}},
    {"videoViewCountRenderer": {"viewCount": {"simpleText": "1,234,567 views"}}},
    {"dateText": {"simpleText": "Dec 5, 2025"}},
    {"title": {"runs": [{"text": "Meu "}, {"text": "titulo"}]}},
    {"attributedDescription": {"content": "descricao"}},
]}}


class TestPagina(unittest.TestCase):
    def test_ler_extrai_capitulos_data_views_e_titulo(self):
        with mock.patch.object(pagina, "baixar", return_value=html_de(DADOS)):
            info = pagina.ler("abc")
        self.assertEqual([c["inicio_s"] for c in info["capitulos"]], [0, 3909])
        self.assertEqual((info["views"], info["data"], info["titulo"], info["descricao"]), (1234567, "20251205", "Meu & titulo", "descricao"))

    def test_pagina_sem_dados_devolve_nada(self):
        with mock.patch.object(pagina, "baixar", return_value=b"<html></html>"):
            self.assertIsNone(pagina.ler("abc"))

    def test_numero_com_sufixo(self):
        self.assertEqual(pagina.numero("12K views"), 12000)
        self.assertEqual(pagina.numero("1.5M views"), 1500000)
        self.assertIsNone(pagina.numero("sem número"))

    def test_completar_curtos_usa_o_que_ja_se_sabe_e_limita_as_buscas(self):
        videos = [{"id": f"s{i}", "aba": "shorts", "views": None} for i in range(5)] + [{"id": "l", "aba": "videos", "views": None}]
        conhecidos = {"s0": {"views": 77, "duracao_s": 30, "data_aprox": 5}}
        with mock.patch.object(pagina, "ler", return_value={"views": 9, "data": "20251205"}) as ler:
            coleta.completar_curtos(videos, conhecidos, maximo=2)
        self.assertEqual(ler.call_count, 2)
        self.assertEqual(videos[0]["views"], 77)
        self.assertEqual(videos[1]["views"], 9)
        self.assertIsNone(videos[3]["views"])
        self.assertIsNone(videos[5]["views"])


if __name__ == "__main__":
    unittest.main()
