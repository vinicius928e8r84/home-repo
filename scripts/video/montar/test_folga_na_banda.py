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

    def test_sem_folga_pedida_na_lista_a_saida_fica_igual_a_da_main(self):
        for fu in (0.1667, 0.18, 0.15, 0.3):
            self.assertIsNone(self._a_menos(fu))

    def test_folga_pedida_acima_do_alvo_perde_um_quadro_e_fica_na_banda(self):
        antes, depois = self._a_menos(0.1667, folga=0.12)
        self.assertAlmostEqual(antes - depois, 1 / 30)
        self.assertGreaterEqual(depois, 0.08)

    def test_pausa_no_alvo_ou_na_borda_de_baixo_fica_como_esta(self):
        self.assertIsNone(self._a_menos(0.0667, folga=0.08))
        self.assertIsNone(self._a_menos(0.1, folga=0.08))
        self.assertIsNone(self._a_menos(0.1667, folga=0.2))

    def test_fim_de_cena_e_fim_extra_ficam_intactos(self):
        self.assertIsNone(self._a_menos(0.3, emenda="#", folga=0.08))
        self.assertIsNone(self._a_menos(0.2, fim_extra=0.05, folga=0.08))


class RegraDaFolga(unittest.TestCase):
    def _avaliar(self, fu, ult=None, **mais):
        from scripts.video.montar import regras
        m = {"fim_som": 10.0, "colada": False, "som_depois": 13.0}
        with mock.patch.object(regras, "_quem", return_value="trecho 1"), mock.patch.object(regras, "emenda_solta", return_value=False):
            return regras._avaliar_folga(_P(), _t(**mais), m, (0.3, fu, 10.0 + fu, ult or {}))[1]

    def test_sem_pedido_na_lista_continua_exigindo_a_folga_inteira(self):
        self.assertIn("viol", self._avaliar(0.12))
        self.assertIn("viol", self._avaliar(0.12, {"fim_ajuste": (0.1667, 0.1333)}))
        self.assertNotIn("viol", self._avaliar(0.15))

    def test_pedida_na_lista_so_precisa_da_banda(self):
        self.assertNotIn("viol", self._avaliar(0.10, folga=0.08))
        self.assertIn("viol", self._avaliar(0.05, folga=0.08))


class ConferirUsaOMesmoPiso(unittest.TestCase):
    def _viol(self, depois, **mais):
        from scripts.video.conferir import bordas
        P = _P()
        P.trechos = [_t(**mais)]
        tr = {"k": 0, "num": 1, "cena": 1, "t1": 5.0, "continua": False, "internos": [], "enxerto": None, "t0": 1.0, "pre_plano": 0.1, "gravado_antes": None, "gravado_depois": None}
        with mock.patch.object(bordas, "mascara_de_fala"), mock.patch.object(bordas, "trocas_de_cena"), mock.patch.object(bordas, "trechos_no_video", return_value=[tr]), \
                mock.patch.object(bordas, "_medir", return_value=(0.2, depois, [])):
            return bordas.medir_bordas(SimpleNamespace(parte=P, db=lambda: None))[1]

    def test_o_piso_do_conferir_e_o_do_montar(self):
        self.assertTrue(self._viol(0.08))
        self.assertFalse(self._viol(0.06, folga=0.08))
        self.assertTrue(self._viol(0.04, folga=0.08))


if __name__ == "__main__":
    unittest.main()
