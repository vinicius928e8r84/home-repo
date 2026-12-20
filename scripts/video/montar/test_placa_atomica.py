import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from scripts.video.montar import placa as modulo


class PlacaAtomica(unittest.TestCase):
    def test_o_arquivo_final_so_aparece_inteiro(self):
        with tempfile.TemporaryDirectory() as d:
            P = SimpleNamespace(trab=Path(d), fontes={0: SimpleNamespace(video="v.mp4")}, pd=SimpleNamespace(mapa=SimpleNamespace(quadros_da_placa=1)))
            t = {"fonte": 0, "inicio": 0.0, "fim": 1.0, "i": 0}
            visto = []
            original = modulo.Image.Image.save

            def espia(self, caminho, *a, **k):
                visto.append(Path(caminho).exists() or Path(caminho) == modulo._arquivo(P, t, 1))
                return original(self, caminho, *a, **k)

            with mock.patch.object(modulo, "_um_quadro", return_value=np.zeros((4, 4, 3), np.uint8)), mock.patch.object(modulo.Image.Image, "save", espia):
                modulo.placa(P, t)
            self.assertEqual([False], visto)
            self.assertTrue(modulo._arquivo(P, t, 1).exists())
            self.assertEqual(1, len(list(Path(d, "placas").iterdir())))


if __name__ == "__main__":
    unittest.main()
