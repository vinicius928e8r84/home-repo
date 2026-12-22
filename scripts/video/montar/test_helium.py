import unittest
from types import SimpleNamespace

from scripts.video.montar import helium
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao


@exige_numpy
class Helium(unittest.TestCase):
    def test_cinco_eventos_com_numero_barra_chapeu_titulo_e_regua(self):
        P = SimpleNamespace(pd=_padrao())
        ev = helium.eventos(P, (1.0, 4.0), ("01", "What it is"))
        self.assertEqual(len(ev), 5)
        self.assertTrue(ev[0].endswith("}01"))
        self.assertTrue(ev[2].endswith("}CHAPTER"))
        self.assertTrue(ev[3].endswith("}What it is"))
        self.assertIn("\\p1", ev[1])
        self.assertIn("\\p1", ev[4])
        self.assertIn("0:00:01.00,0:00:04.00", ev[0])

    def test_barra_e_texto_ficam_nos_vaos_pedidos(self):
        import re
        P = SimpleNamespace(pd=_padrao())
        h = P.pd.etiqueta.helium
        ev = helium.eventos(P, (1.0, 4.0), ("01", "What it is"))
        pos = [tuple(map(int, re.search(r"\\pos\((\d+),(\d+)\)", e).groups())) for e in ev]
        self.assertEqual(pos[0], (h.x, h.y))
        from scripts.video.montar.legenda_largura import _medir
        wn = _medir("01", P.pd.etiqueta.arquivo_da_fonte, h.numero_tamanho)
        self.assertEqual(pos[1][0], round(h.x + wn + h.vao_barra))
        self.assertEqual(pos[1][1], h.y + 18)
        self.assertEqual(pos[2], (pos[1][0] + h.vao_texto, h.y + 12))
        self.assertEqual(pos[3], (pos[1][0] + h.vao_texto, h.y + 36))
        self.assertEqual(pos[4], (pos[1][0] + h.vao_texto, h.y + 108))

    def test_emblema_nao_chega_na_legenda_nem_na_camera(self):
        pd = _padrao()
        h = pd.etiqueta.helium
        self.assertEqual(pd.etiqueta.modo, "helium")
        self.assertLess(h.y + 108 + h.regua_traco, 1080 - pd.legenda.margem_baixo - 46 - 20)

    def test_barra_vertical_tem_a_altura_pedida(self):
        pontos = [tuple(map(float, p.split())) for p in helium.barra(80, 5, 2.3)[2:].split(" l ")]
        ys = [y for _, y in pontos]
        self.assertEqual((min(ys), max(ys)), (0.0, 80.0))


if __name__ == "__main__":
    unittest.main()
