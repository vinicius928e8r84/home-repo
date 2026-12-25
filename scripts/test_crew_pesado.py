import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from scripts import crew_pesado


class Crew:
    def __init__(self, estado):
        self.STATE = estado
        self.eventos = []

    def now(self):
        return "agora"

    def emit(self, tipo, nome, **extra):
        self.eventos.append((tipo, nome, extra))

    def module(self, nome):
        from scripts import crew_fila
        crew_fila.Fail = crew_pesado.Fail
        return crew_fila


class FakeFail(Exception):
    pass


class PesadoTest(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.crew = Crew(self.pasta.name)
        for patch in (mock.patch.object(crew_pesado, "crew", self.crew), mock.patch.object(crew_pesado, "Fail", FakeFail),
                      mock.patch.object(crew_pesado, "SONDA_SEGUNDOS", 0.02), mock.patch.object(crew_pesado, "memoria_livre_gib", lambda: 99),
                      mock.patch.object(crew_pesado, "envolver", lambda cmd, dono: cmd)):
            patch.start()
            self.addCleanup(patch.stop)

    def log(self):
        with open(os.path.join(self.pasta.name, "_log", "pesado.jsonl"), encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def dormir(self, segundos):
        return [sys.executable, "-c", "import time; time.sleep(%s)" % segundos]

    def test_roda_o_comando_registra_e_devolve_o_codigo(self):
        rc = crew_pesado.rodar([sys.executable, "-c", "raise SystemExit(7)"], "normal", 2, 5)
        self.assertEqual(rc, 7)
        self.assertEqual(self.log()[0]["rc"], 7)
        self.assertEqual(self.crew.eventos[0][0], "pesado")
        self.assertEqual(os.listdir(os.path.join(self.pasta.name, "_pesado")), ["vez.json.lock"])

    def test_sem_memoria_espera(self):
        with mock.patch.object(crew_pesado, "memoria_livre_gib", lambda: 1):
            fim = []
            t = threading.Thread(target=lambda: fim.append(crew_pesado.rodar(self.dormir(0), "normal", 2, 5)))
            t.start()
            t.join(0.3)
            self.assertTrue(t.is_alive())
        t.join(5)
        self.assertEqual(fim, [0])
        self.assertGreater(self.log()[0]["espera_s"], -1)

    def test_no_maximo_n_juntas_e_o_dono_passa_na_frente(self):
        ordem = []

        def uma(nome, prio, segundos):
            crew_pesado.rodar(self.dormir(segundos), prio, 1, 5)
            ordem.append(nome)

        ta = threading.Thread(target=uma, args=("a", "normal", 0.8))
        ta.start()
        time.sleep(0.3)
        tb = threading.Thread(target=uma, args=("b", "normal", 0))
        tb.start()
        time.sleep(0.1)
        tc = threading.Thread(target=uma, args=("c", "dono", 0))
        tc.start()
        for t in (ta, tb, tc):
            t.join(10)
        self.assertEqual(ordem, ["a", "c", "b"])

    def test_ficha_de_processo_morto_nao_segura_a_vaga(self):
        os.makedirs(os.path.join(self.pasta.name, "_pesado"))
        morta = dict(id="morta", pid=2 ** 22 + 1, em=0, estado="roda", prioridade="normal", comando="x", worker="w")
        crew_pesado.gravar(morta)
        self.assertEqual(crew_pesado.rodar(self.dormir(0), "normal", 1, 5), 0)

    def test_codigo_de_sinal_vira_128_mais_o_sinal(self):
        rc = crew_pesado.rodar(["sh", "-c", "kill -9 $$"], "normal", 2, 5)
        self.assertEqual(rc, 137)

    def test_o_log_nao_guarda_argumentos(self):
        crew_pesado.rodar(["true", "--token=TESTE"], "normal", 2, 5)
        self.assertNotIn("TESTE", json.dumps(self.log()))

    def test_o_comando_recebe_o_pedido_e_a_espera(self):
        self.assertEqual(crew_pesado.rodar(["sh", "-c", 'test -n "$CREW_PESADO_ID" && test "$CREW_PESADO_ESPERA_S" -ge 0'], "normal", 2, 5), 0)

    def test_a_vaga_segue_o_comando_e_nao_o_pesado(self):
        os.makedirs(os.path.join(self.pasta.name, "_pesado"))
        filho = subprocess.Popen(self.dormir(5))
        self.addCleanup(filho.kill)
        ficha = dict(id="x", pid=2 ** 22 + 1, filho=filho.pid, em=0, estado="roda", prioridade="normal", comando="x", worker="w")
        crew_pesado.gravar(ficha)
        self.assertFalse(crew_pesado.minha_vez(dict(id="y", pid=os.getpid(), em=1, estado="espera", prioridade="normal"), 1, 5))

    def test_traco_traco_antes_do_comando(self):
        from importlib import reload
        reload(crew_pesado)
        self.assertEqual(crew_pesado.envolver(["-p", "MemoryMax=infinity"], False)[-3:], ["--", "-p", "MemoryMax=infinity"])

    def test_envoltura_limita_memoria_e_prioriza_o_dono(self):
        from importlib import reload
        reload(crew_pesado)
        normal = crew_pesado.envolver(["x"], False)
        dono = crew_pesado.envolver(["x"], True)
        self.assertEqual(normal[:3], ["nice", "-n", "19"])
        self.assertIn("MemoryMax=3G", normal)
        self.assertEqual(dono[:3], ["nice", "-n", "5"])
        self.assertIn("CPUWeight=1000", dono)


if __name__ == "__main__":
    unittest.main()
