import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_dono_cabelo import _m

LADO = 450
CAIXA = (400, 400, 600, 600)
PEDACOS = {
    "cabelo": (230, 270, 300, 308, 5), "fraco": (176, 188, 200, 300, 2), "longe_do_cabelo": (336, 344, 220, 280, 5),
    "mao_longe": (220, 250, 90, 110, 200), "isolada": (150, 180, 362, 380, 200), "ponte_da_isolada": (150, 180, 354, 362, 5),
    "mao_perto": (260, 290, 340, 358, 200), "migalha": (260, 290, 362, 370, 5),
}
LEITURA = {
    "cabelo": (480, 520, 612, 614), "fraco": (356, 372, 440, 560), "longe_do_cabelo": (676, 684, 440, 560),
    "mao_longe": (460, 490, 185, 215), "isolada": (310, 350, 730, 755), "ponte_da_isolada": (310, 350, 710, 720),
    "mao_perto": (530, 570, 690, 710), "migalha": (530, 570, 728, 738),
}


def _leitura(m):
    import numpy as np
    from scripts.video.montar import dono
    rec = np.zeros((2 * LADO, 2 * LADO, 3), np.uint8)
    placa = np.zeros((LADO, LADO, 3), np.int16)
    rec[400:600, 400:600] = 200
    for y0, y1, x0, x1, v in PEDACOS.values():
        rec[2 * y0:2 * y1, 2 * x0:2 * x1] = v
    saida = np.asarray(dono.mascara(rec, placa, CAIXA, m))
    return {k: int(saida[a:b, c:d].max()) for k, (a, b, c, d) in LEITURA.items()}


def _com(**mudar):
    m = _m()
    for k, v in mudar.items():
        setattr(m, k, v)
    return m


NORMAL = {"cabelo": 255, "fraco": 0, "longe_do_cabelo": 0, "mao_longe": 0, "isolada": 0, "ponte_da_isolada": 0, "mao_perto": 255, "migalha": 0}


def _so(**mudou):
    return {**NORMAL, **mudou}


@exige_numpy
class BordaDoDono(unittest.TestCase):
    def _tocando_so(self, quais):
        from scripts.video.montar import dono
        original, vez = dono._tocando, [0]

        def troca(meio, caixa, folga=0):
            vez[0] += 1
            return original(meio, caixa, folga) if vez[0] in quais else meio
        return mock.patch.object(dono, "_tocando", troca)

    def test_normal_guarda_cabelo_e_mao_que_tocam_e_solta_o_resto(self):
        self.assertEqual(_leitura(_com()), NORMAL)

    def test_mutante_borda_fraca_e_limiar_baixo(self):
        from scripts.video.montar import dono
        with mock.patch.object(dono, "_borda_fraca", lambda d, f, m: f & False):
            self.assertEqual(_leitura(_com()), _so(cabelo=0))
        self.assertEqual(_leitura(_com(limiar_baixo=8)), _so(cabelo=0))
        self.assertEqual(_leitura(_com(limiar_baixo=0)), _so(fraco=255))

    def test_mutante_alcance_do_cabelo(self):
        self.assertEqual(_leitura(_com(alcance_do_cabelo=40)), _so(longe_do_cabelo=255))
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaises(ErroDeMontagem):
            _leitura(_com(alcance_do_cabelo=0))

    def test_mutante_alcance_da_mao(self):
        todas = dict(mao_longe=255, isolada=255, ponte_da_isolada=255, migalha=255)
        self.assertEqual(_leitura(_com(alcance_da_mao=150)), _so(**todas))
        self.assertEqual(_leitura(_com(alcance_da_mao=200)), _so(**todas))
        self.assertEqual(_leitura(_com(alcance_da_mao=0)), _so(mao_perto=0))

    def test_mutante_cada_tocando_tem_o_seu_trabalho(self):
        with self._tocando_so({2}):
            self.assertEqual(_leitura(_com()), _so(isolada=255, ponte_da_isolada=255))
        with self._tocando_so({1}):
            self.assertEqual(_leitura(_com()), _so(migalha=255))
        with self._tocando_so({1, 2}):
            self.assertEqual(_leitura(_com()), NORMAL)
