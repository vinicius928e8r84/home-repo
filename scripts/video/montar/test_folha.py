import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from scripts.video.montar import relatorio


class Folha(unittest.TestCase):
    def test_le_quadros_juntos_e_mantem_cada_um_no_seu_lugar(self):
        juntos = threading.Barrier(relatorio.QUADROS_JUNTOS, timeout=5)

        def quadro(pd, arq, t, tamanho):
            juntos.wait()
            return np.full((270, 480, 3), int(t) * 20, dtype=np.uint8)

        P = SimpleNamespace(pd=SimpleNamespace(folha=SimpleNamespace(passo_longo=5, passo_curto=2, passo_longo_acima_de=120)), nome="p")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(relatorio, "quadro_rgb", side_effect=quadro), \
                mock.patch.object(relatorio, "_duracao", return_value=8.0), mock.patch.object(relatorio, "dizer"), \
                mock.patch.object(relatorio.Image.Image, "save", autospec=True) as salvar:
            P.raiz = Path(tmp)
            relatorio.folha(P, "v.mp4")
        folha = salvar.call_args.args[0]
        self.assertEqual([folha.getpixel((j * 480 + 240, 200))[0] for j in range(4)], [20, 60, 100, 140])


if __name__ == "__main__":
    unittest.main()
