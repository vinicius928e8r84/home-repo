import unittest
from types import SimpleNamespace

from scripts.video.montar import rodape
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao


class Faixa(unittest.TestCase):
    def test_faixa_e_poligono_fechado_com_espessura(self):
        f = rodape.faixa(100, 4, 1.0)
        pontos = [tuple(map(float, p.split())) for p in f[2:].split(" l ")]
        ys = [y for _, y in pontos]
        self.assertGreaterEqual(max(ys) - min(ys), 4)
        self.assertEqual(pontos[0][0], pontos[-1][0])


@exige_numpy
class Assinatura(unittest.TestCase):
    def test_mesma_caixa_em_toda_cena_com_um_texto_e_um_traco(self):
        P = SimpleNamespace(pd=_padrao())
        a = rodape.assinatura(P, (1.0, 4.0), ("01", "What it is"))
        b = rodape.assinatura(P, (50.0, 53.0), ("07", "The order"))
        self.assertEqual(len(a), 2)
        pos = lambda ev: [e.split("\\pos(")[1].split(")")[0] for e in ev]
        self.assertEqual(pos(a), pos(b))
        self.assertIn("01 / What it is", a[0])

    def test_o_padrao_usa_assinatura_e_a_caixa_nao_chega_na_legenda(self):
        pd = _padrao()
        a = pd.etiqueta.assinatura
        self.assertEqual(pd.etiqueta.modo, "assinatura")
        meio = pd.quadro.largura // 2
        self.assertLess(a.x + 532, meio - pd.legenda.largura_max // 2)
