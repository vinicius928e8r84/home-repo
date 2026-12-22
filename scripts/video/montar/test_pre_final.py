import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.montar import comando, pre_voo
from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_aceleracao import _P


@exige_numpy
class PreFinal(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.p = _P(1.09, 1.09)
        self.p.trab = Path(pasta.name)

    def medir(self, fim=1.5, pulo=False):
        import numpy as np
        from scripts.video.conferir import base, bordas, som

        taxa = base.TAXA
        x = np.zeros(4 * taxa)
        for a, b in [(0.5, fim), (2.5, 3.5)]:
            i, j = int(a * taxa), int(b * taxa)
            x[i:j] = 0.3 * np.sin(np.arange(j - i) * 0.03)
        if pulo:
            x[2 * taxa:2 * taxa + 2400] = 0.95
        trechos = [dict(k=k, num=k + 1, cena=1, t0=2*k, t1=2*k+2, emenda=".", internos=[], continua=False) for k in range(2)]
        with mock.patch.object(base, "decodificar_som", return_value=np.column_stack((x, x))), \
             mock.patch.object(bordas, "trocas_de_cena", return_value=[]), \
             mock.patch.object(bordas, "trechos_no_video", return_value=trechos), \
             mock.patch.object(som, "trechos_no_video", return_value=trechos):
            return pre_voo.avisos_do_som(self.p)

    def test_som_limpo(self):
        self.assertEqual(self.medir(), {"folga antes": [], "folga depois": [], "emendas": []})

    def test_folga_curta(self):
        self.assertIn("trecho 1", self.medir(fim=1.99)["folga depois"][0])

    def test_pulo_na_emenda(self):
        self.assertIn("estalo", self.medir(pulo=True)["emendas"][0])

    def test_avisa_antes_do_final_sem_impedir_render(self):
        from scripts.video.montar import final

        self.p.trechos[1]["velocidade"] = 1.5
        (self.p.trab / "legendas.ass").write_text("Dialogue: 0,0:00:00.00,0:00:01.00,Fala,,0,0,0,,são 200\n", encoding="utf-8")
        def render(P):
            return json.loads((P.trab / "pre-final.json").read_text(encoding="utf-8"))

        with mock.patch.object(pre_voo, "avisos_do_som", side_effect=OSError("sem som")), \
             mock.patch.object(pre_voo, "dizer") as dizer, mock.patch.object(final, "final", side_effect=render) as fim:
            dict(comando._etapas(self.p))["final"]()
            fim.assert_called_once_with(self.p)
            self.assertIn("200", str(dizer.call_args_list))
            avisos = render(self.p)
            self.assertIn("200", avisos["número sem destaque"][0])
            self.assertIn("1.50", avisos["aceleração"][0])
            self.assertEqual(avisos["som não medido"], ["sem som"])
