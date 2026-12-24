import unittest

from scripts.video.juntar import textos

CORTES = "# a\n\ntexto\n\n| # | Cena | Original | De – até (no original) | Entra em (vídeo final) | Tela | Zoom | Emenda | Fala |\n|---|---|---|---|---|---|---|---|---|\n| 1 | 1 | `a.mp4` | 00:00.00 – 00:02.00 | 00:01.50 | camera | 100% | `.` | Hi there |\n"


class Textos(unittest.TestCase):
    def test_a_segunda_parte_entra_depois_da_primeira(self):
        um = "[Events]\nDialogue: 0,0:00:01.00,0:00:02.50,Fala,,0,0,0,,one, two\n"
        self.assertEqual(textos.legendas([um, um], [0.0, 352.25]).splitlines(),
                         ["[Events]", "Dialogue: 0,0:00:01.00,0:00:02.50,Fala,,0,0,0,,one, two", "Dialogue: 0,0:05:53.25,0:05:54.75,Fala,,0,0,0,,one, two"])

    def test_lista_numera_seguido_e_soma_o_tempo_da_emenda(self):
        linhas = [linha for linha in textos.lista_de_cortes("v", ["a", "b"], [CORTES, CORTES], [0.0, 352.25]).splitlines() if textos.LINHA_DE_CORTE.match(linha)]
        self.assertEqual([linha.split(" | ")[0] for linha in linhas], ["| 1", "| 2"])
        self.assertEqual([linha.split(" | ")[4] for linha in linhas], ["00:01.50", "05:53.75"])

    def test_o_revisar_le_a_lista_do_video_inteiro(self):
        texto = textos.lista_de_cortes("v", ["a", "b"], [CORTES, CORTES], [0.0, 352.25])
        self.assertEqual(texto.count("| # | Cena |"), 1)
        self.assertTrue(texto.startswith("# v: lista de cortes, juntada de a, b\n"))
