import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy


def _P(cenas):
    trechos = [{"emenda": ",", "cena": c} for c in cenas]
    return SimpleNamespace(pd=SimpleNamespace(legenda=SimpleNamespace(vao=5.0)), trechos=trechos)


def _palavras(ks):
    return [{"w": f"p{i}", "t": i * 0.3, "e": i * 0.3 + 0.2, "k": k} for i, k in enumerate(ks)]


@exige_numpy
class LegendaNaoAtravessaCena(unittest.TestCase):
    def _falas(self, cenas, ks):
        from scripts.video.montar import legenda
        with mock.patch.object(legenda, "velocidade_em", return_value=1.0):
            return legenda._falas(_P(cenas), _palavras(ks))

    def test_emenda_de_virgula_na_mesma_cena_continua_a_fala(self):
        self.assertEqual(len(self._falas([1, 1], [0, 0, 1, 1])), 1)

    def test_emenda_de_virgula_entre_cenas_parte_a_fala(self):
        self.assertEqual([len(f) for f in self._falas([1, 2], [0, 0, 1, 1])], [2, 2])

    def test_bloco_curto_nao_se_junta_com_o_da_outra_cena(self):
        from scripts.video.montar import legenda
        P = _P([1, 2])
        grupos = [_palavras([0])[:1], [dict(_palavras([1, 1])[1], k=1)]]
        self.assertIsNone(legenda._par_que_cabe(P, grupos, 0, lambda _: 10 ** 6, SimpleNamespace()))
        P = _P([1, 1])
        with mock.patch.object(legenda, "largura", return_value=1):
            self.assertEqual(legenda._par_que_cabe(P, grupos, 0, lambda _: 10 ** 6, SimpleNamespace()), 0)


if __name__ == "__main__":
    unittest.main()
