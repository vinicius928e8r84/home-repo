import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import padrao


def _P(fim_som=10.0):
    m = {"fim_som": fim_som, "som_depois": fim_som + 3, "colada": False}
    return SimpleNamespace(pd=padrao.carregar(), trechos=[{"i": 0}, {"i": 1}], medida=lambda t: m)


def _t(**mais):
    return {"i": 0, "emenda": ".", "fim": 10.3, "fixa": False, "recorte": None, **mais}


class UmQuadroAMenos(unittest.TestCase):
    def _a_menos(self, fu, **mais):
        from scripts.video.montar.plano import _quadro_a_menos
        fim = {"f0": 0, "n": round((10.0 + fu) * 30)}
        return _quadro_a_menos(_P(), 0, _t(**mais), fim)

    def test_pausa_acima_do_alvo_perde_um_quadro_e_cai_na_banda(self):
        antes, depois = self._a_menos(0.1667)
        self.assertAlmostEqual(antes - depois, 1 / 30)
        self.assertGreaterEqual(depois, 0.08)
        self.assertLessEqual(depois, 0.15)

    def test_pausa_no_alvo_ou_na_borda_de_baixo_fica_como_esta(self):
        self.assertIsNone(self._a_menos(0.15))
        self.assertIsNone(self._a_menos(0.0667, folga=0.08))
        self.assertIsNone(self._a_menos(0.1, folga=0.08))
        self.assertIsNone(self._a_menos(0.0667))

    def test_folga_pedida_na_lista_e_o_alvo_dela(self):
        self.assertIsNotNone(self._a_menos(0.1333, folga=0.08))
        self.assertIsNone(self._a_menos(0.1667, folga=0.2))

    def test_fim_de_cena_e_fim_extra_ficam_intactos(self):
        self.assertIsNone(self._a_menos(0.3, emenda="#"))
        self.assertIsNone(self._a_menos(0.2, fim_extra=0.05))


class RegraDaFolga(unittest.TestCase):
    def _avaliar(self, fu, ult=None, **mais):
        from scripts.video.montar import regras
        m = {"fim_som": 10.0, "colada": False, "som_depois": 13.0}
        with mock.patch.object(regras, "_quem", return_value="trecho 1"), mock.patch.object(regras, "emenda_solta", return_value=False):
            return regras._avaliar_folga(_P(), _t(**mais), m, (0.3, fu, 10.0 + fu, ult or {}))[1]

    def test_sem_pedido_na_lista_continua_exigindo_a_folga_inteira(self):
        self.assertIn("viol", self._avaliar(0.12))
        self.assertNotIn("viol", self._avaliar(0.15))

    def test_pausa_que_o_montar_encurtou_ou_pedida_na_lista_so_precisa_da_banda(self):
        self.assertNotIn("viol", self._avaliar(0.12, {"fim_ajuste": (0.1667, 0.1333)}))
        self.assertNotIn("viol", self._avaliar(0.10, folga=0.08))
        self.assertIn("viol", self._avaliar(0.05, folga=0.08))
        self.assertIn("viol", self._avaliar(0.05, {"fim_ajuste": (0.1, 0.05)}))


if __name__ == "__main__":
    unittest.main()
