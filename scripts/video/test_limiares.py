import os
import unittest

from scripts.video import limiares, medir

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SECOES = {"alinhamento", "forte", "pausas", "contorno", "faixa_de_tom", "pausas_na_cor", "ritmo", "cor"}


class Limiares(unittest.TestCase):
    def test_todo_limiar_da_prosodia_vive_no_arquivo_de_dados(self):
        dados = limiares.carregar()
        self.assertTrue(SECOES <= set(dados))
        self.assertIn("provisorio", dados["estado"])

    def test_os_modulos_leem_o_mesmo_dado(self):
        from scripts.video import enfase, prosodia, prosodia_alinhar, prosodia_medidas
        self.assertIs(enfase.F, limiares.LIMIARES["forte"])
        self.assertIs(prosodia.FAIXA, limiares.LIMIARES["faixa_de_tom"])
        self.assertIs(prosodia_medidas.PAUSAS, limiares.LIMIARES["pausas"])
        self.assertEqual(prosodia_alinhar.ACHADO_MINIMO, limiares.LIMIARES["alinhamento"]["achado_minimo"])

    def test_o_resultado_grava_os_limiares_usados(self):
        self.assertEqual(medir.resultado([], medir.Opcoes())["limiares"], limiares.LIMIARES)

    def test_travas_cita_o_arquivo_como_provisorio(self):
        with open(os.path.join(RAIZ, "docs", "video", "travas.md"), encoding="utf-8") as arquivo:
            texto = arquivo.read()
        self.assertIn("prosodia-limiares.json", texto)
        self.assertIn("provisórios", texto)


if __name__ == "__main__":
    unittest.main()
