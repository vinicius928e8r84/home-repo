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

    def test_soma_cpu_por_fase_e_o_resto_vai_para_resto(self):
        fases.abrir()
        with fases.fase("cursor"):
            _queimar(0.05)
        _queimar(0.05)
        fases.fechar(10)
        t = fases._total
        self.assertGreaterEqual(t["cursor"], 0.05)
        self.assertGreaterEqual(t["resto"], 0.04)
        self.assertEqual(t["quadros"], 10)
        self.assertIn("cursor", fases.tabela())
        self.assertIn("10 quadros", fases.tabela())

    def test_cpu_de_processo_externo_entra_na_fase_sem_virar_resto(self):
        fases.abrir()
        p = subprocess.Popen(["python3", "-c", "import time\nt=time.process_time()\nwhile time.process_time()-t<0.3: pass\ntime.sleep(2)"])
        time.sleep(0.8)
        fases.somar("codificar", fases.cpu_do_processo(p.pid))
        p.kill()
        p.wait()
        _queimar(0.05)
        fases.fechar(1)
        self.assertGreaterEqual(fases._total["codificar"], 0.25)
        self.assertTrue(0.04 <= fases._total["resto"] < 0.15, fases._total["resto"])

    def test_sem_abrir_nao_registra_nada(self):
        with fases.fase("cursor"):
            pass
        fases.somar("codificar", 5.0)
        fases.fechar(3)
        self.assertEqual(fases.tabela(), "")


if __name__ == "__main__":
    unittest.main()
