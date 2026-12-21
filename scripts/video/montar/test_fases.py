import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from scripts.video.montar import fases

BUSCA = "import time\nt=time.process_time()\nwhile time.process_time()-t<0.3: pass\ntime.sleep(5)"


class Relogio:
    def __init__(self):
        self.agora = 0.0

    def gasta(self, s):
        self.agora += s


class Fases(unittest.TestCase):
    def setUp(self):
        fases.zerar()
        fases._aqui.f = {}
        self.r = Relogio()
        self.relogio = mock.patch.object(fases.time, "thread_time", lambda: self.r.agora)
        self.relogio.start()

    def tearDown(self):
        self.relogio.stop()
        fases._aqui.f = None

    def test_mede_a_cpu_da_funcao_embrulhada(self):
        fases._medindo("cursor", lambda: self.r.gasta(0.5))()
        self.assertEqual(fases._aqui.f["cursor"], 0.5)

    def test_resize_e_o_que_sobra_da_camada_sem_cursor_e_mascara(self):
        def camada(_self, _q):
            fases._medindo("cursor", lambda: self.r.gasta(0.2))()
            fases._medindo("mascara", lambda: self.r.gasta(0.3))()
            self.r.gasta(1.0)
        fases._camada(camada)(None, None)
        self.assertAlmostEqual(fases._aqui.f["resize"], 1.0)

    def test_fundo_revelado_nao_conta_como_mapa_pronto(self):
        for pronto, fase in ((object(), "mapa pronto"), (None, "fundo")):
            fases._aqui.f = {}
            base = mock.Mock(pronto=pronto)
            fases._base_quadro(lambda *a: self.r.gasta(1.0))(base, 0, 0)
            self.assertEqual(list(fases._aqui.f), [fase])

    def test_cpu_de_processo_filho_entra_na_fase_e_marca_fora(self):
        p = subprocess.Popen([sys.executable, "-c", BUSCA])
        time.sleep(0.8)
        fases._filho("pintor", p)
        p.kill()
        p.wait()
        self.assertGreaterEqual(fases._aqui.f["pintor"], 0.25)
        self.assertEqual(fases._aqui.f["_fora"], fases._aqui.f["pintor"])

    def test_fechar_do_decodificador_soma_a_cpu_dele_em_ler_fonte(self):
        p = subprocess.Popen([sys.executable, "-c", BUSCA])
        time.sleep(0.8)
        fechado = []
        fases._fechando_rgb(lambda proc: fechado.append(proc))(p)
        p.kill()
        p.wait()
        self.assertEqual(fechado, [p])
        self.assertGreaterEqual(fases._aqui.f["ler fonte"], 0.25)

    def test_codificador_devolve_o_codigo_de_saida_e_soma_a_cpu(self):
        for codigo in (0, 3):
            fases._aqui.f = {}
            abre = fases._codificador(lambda c=codigo: subprocess.Popen([sys.executable, "-c", f"import sys\nt=__import__('time').process_time()\nwhile __import__('time').process_time()-t<0.2: pass\nsys.exit({c})"]))
            self.assertEqual(abre().wait(), codigo)
            self.assertGreaterEqual(fases._aqui.f["codificar"], 0.15)

    def test_codificador_fora_da_medicao_usa_o_wait_normal(self):
        fases._aqui.f = None
        proc = fases._codificador(lambda: subprocess.Popen([sys.executable, "-c", "import sys\nsys.exit(5)"]))()
        self.assertEqual(proc.wait(), 5)

    def test_gravar_soma_no_total_e_o_resto_e_o_que_nenhuma_fase_explica(self):
        def grava(P, p, destino):
            fases._medindo("cursor", lambda: self.r.gasta(0.5))()
            fases._de_fora("codificar", 9.0)
            self.r.gasta(0.25)
            return True
        self.assertTrue(fases._gravar(grava)(None, {"n": 7}, None))
        self.assertEqual(fases._total["quadros"], 7)
        self.assertEqual(fases._total["resto"], 0.25)
        self.assertEqual(fases._total["codificar"], 9.0)
        self.assertIn("7 quadros", fases.tabela())

    def test_cada_thread_tem_o_seu_acumulador(self):
        ponto, vistos = threading.Barrier(2, timeout=10), {}

        def clipe(nome, fase):
            def grava(P, p, destino):
                fases._soma(fase, 1.0)
                ponto.wait()
                vistos[nome] = dict(fases._aqui.f)
                ponto.wait()
                return True
            fases._gravar(grava)(None, {"n": 1}, None)
        a = threading.Thread(target=clipe, args=("a", "cursor"))
        b = threading.Thread(target=clipe, args=("b", "mascara"))
        a.start(), b.start(), a.join(), b.join()
        self.assertEqual(vistos["a"], {"cursor": 1.0})
        self.assertEqual(vistos["b"], {"mascara": 1.0})
        self.assertEqual((fases._total["cursor"], fases._total["mascara"], fases._total["quadros"]), (1.0, 1.0, 2))


if __name__ == "__main__":
    unittest.main()
