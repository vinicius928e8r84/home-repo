import subprocess
import time
import unittest

from scripts.video.montar import fases


def _queimar(segundos):
    fim = time.thread_time() + segundos
    while time.thread_time() < fim:
        pass


class Fases(unittest.TestCase):
    def setUp(self):
        fases.zerar()
        fases._aqui.f = {}

    def tearDown(self):
        fases._aqui.f = None

    def test_mede_a_cpu_da_funcao_embrulhada(self):
        fases._medindo("cursor", lambda: _queimar(0.05))()
        self.assertGreaterEqual(fases._aqui.f["cursor"], 0.05)

    def test_resize_e_o_que_sobra_da_camada_sem_cursor_e_mascara(self):
        class D:
            def camada(self, q):
                fases._medindo("cursor", lambda: _queimar(0.02))()
                fases._medindo("mascara", lambda: _queimar(0.03))()
                _queimar(0.1)
        fases._camada(D.camada)(D(), None)
        self.assertGreaterEqual(fases._aqui.f["resize"], 0.1)
        self.assertLess(fases._aqui.f["resize"], 0.15)

    def test_cpu_de_processo_filho_entra_na_fase_e_marca_fora(self):
        p = subprocess.Popen(["python3", "-c", "import time\nt=time.process_time()\nwhile time.process_time()-t<0.3: pass\ntime.sleep(2)"])
        time.sleep(0.8)
        fases._filho("codificar", p)
        p.kill()
        p.wait()
        self.assertGreaterEqual(fases._aqui.f["codificar"], 0.25)
        self.assertEqual(fases._aqui.f["_fora"], fases._aqui.f["codificar"])

    def test_gravar_soma_no_total_e_o_resto_e_o_que_nenhuma_fase_explica(self):
        def grava(P, p, destino):
            with_ = fases._medindo("cursor", lambda: _queimar(0.05))
            with_()
            fases._de_fora("codificar", 0.5)
            _queimar(0.05)
            return True
        self.assertTrue(fases._gravar(grava)(None, {"n": 7}, None))
        self.assertEqual(fases._total["quadros"], 7)
        self.assertTrue(0.04 <= fases._total["resto"] < 0.12, fases._total["resto"])
        self.assertIn("7 quadros", fases.tabela())


if __name__ == "__main__":
    unittest.main()
