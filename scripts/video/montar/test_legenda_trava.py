import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao


@exige_numpy
class LegendaDoEstiloVertical(unittest.TestCase):
    def _blocos(self, pd):
        from scripts.video.montar import legenda
        pd.legenda.destaque = "lista"
        P = SimpleNamespace(pd=pd, cfg={}, raiz=".", trechos=[{"emenda": "."}], telas={})
        pal = [{"w": "hello", "t": 0.0, "e": 0.3, "k": 0, "cena": 1}]
        with mock.patch.object(legenda, "plano", return_value=([{"t": 0.0, "n": 3000, "tela": "camera"}], 40.0)), \
                mock.patch.object(legenda, "palavras_no_corte", return_value=pal), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return legenda.blocos(P)

    def test_padrao_passa_com_46_px_560_px_e_piso_de_040(self):
        pd = _padrao()
        self.assertEqual((pd.legenda.tamanho, pd.legenda.largura_max, pd.legenda.piso), (46, 560, 0.4))
        self.assertTrue(self._blocos(pd))

    def test_mutante_letra_de_54_px_para_a_montagem(self):
        with self.assertRaisesRegex(ErroDeMontagem, "tamanho 54"):
            self._blocos(_padrao(legenda__tamanho=54))

    def test_mutante_piso_de_08_s_para_a_montagem(self):
        with self.assertRaisesRegex(ErroDeMontagem, "piso 0.8"):
            self._blocos(_padrao(legenda__piso=0.8))

    def test_mutante_linha_mais_larga_que_592_px_para_a_montagem(self):
        with self.assertRaisesRegex(ErroDeMontagem, "largura_max 700"):
            self._blocos(_padrao(legenda__largura_max=700))


if __name__ == "__main__":
    unittest.main()
