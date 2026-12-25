import os
import unittest
from unittest import mock

from scripts.video.revisar import feedback, isolado, padrao


class Isolamento(unittest.TestCase):
    def test_com_o_ambiente_trocado_nada_chega_ao_real(self):
        iso = isolado.Isolamento().iniciar()
        padrao.pasta_das_notas()
        feedback.arquivo_de_estado()
        tocou = iso.encerrar()
        self.assertEqual(tocou, [])
        self.assertEqual(len(iso.usados), 2)

    def test_mutante_ambiente_limpo_aponta_para_a_pasta_real_e_e_pego(self):
        iso = isolado.Isolamento().iniciar()
        with mock.patch.dict(os.environ, {}, clear=True):
            padrao.pasta_das_notas()
            feedback.arquivo_de_estado()
        tocou = iso.encerrar()
        self.assertEqual(sorted(str(p) for p in tocou), [os.path.expanduser("~/home-repo/state/crew/_mesa/lavish/state.json"), os.path.expanduser("~/video-dados")])

    def test_o_helper_precisa_ser_usado_pelas_tres_suites_que_geram_pagina(self):
        from pathlib import Path
        pasta = Path(__file__).parent
        for nome in ("test_pagina.py", "test_navegador.py", "test_padrao.py"):
            self.assertIn("isolado.Isolamento", (pasta / nome).read_text(encoding="utf-8"), nome)


if __name__ == "__main__":
    unittest.main()
