import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy


def _m():
    cfg = json.loads((Path(__file__).with_name("padrao.json")).read_text(encoding="utf-8"))["mapa"]
    return SimpleNamespace(**{k: cfg[k] for k in ("limiar", "limiar_baixo", "alcance_do_cabelo", "alcance_da_mao", "abrir", "area_minima", "engordar", "pena")})


def _cena():
    import numpy as np
    rec = np.zeros((700, 700, 3), np.uint8)
    placa = np.zeros((350, 350, 3), np.int16)
    rec[400:600, 400:600] = 200
    rec[20:60, 20:60] = 200
    return rec, placa


def _fora(m):
    import numpy as np
    from scripts.video.montar import dono
    rec, placa = _cena()
    saida = np.asarray(dono.mascara(rec, (placa, (400, 400, 600, 600)), m))
    return int(saida[10:80, 10:80].max()), int(saida[450:550, 450:550].min())


@exige_numpy
class CabeloSolto(unittest.TestCase):
    def test_mutante_sem_filtro_de_componentes_o_cabelo_solto_entra_na_mascara(self):
        fora, dentro = _fora(_m())
        self.assertEqual(fora, 0)
        self.assertEqual(dentro, 255)
        from scripts.video.montar import dono
        with mock.patch.object(dono, "_tocando", lambda meio, caixa, folga=0: meio):
            fora, _ = _fora(_m())
        self.assertGreater(fora, 0)
