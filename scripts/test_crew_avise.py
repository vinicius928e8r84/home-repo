import json
import os
import signal
import subprocess
import sys
import time
import unittest

from scripts import crew, crew_pasta

CREW = os.path.join(crew.ROOT, "scripts", "crew.py")
LIMITE = 30


class Avise(unittest.TestCase):
    def setUp(self):
        crew_pasta.ambiente_isolado(self)
        self.estado = crew_pasta.pasta_temporaria(self, "crew-avise-")
        self.antes = crew.STATE
        crew.STATE = self.estado
        self.addCleanup(setattr, crew, "STATE", self.antes)
        self.avise = crew.module("crew_avise")

    def pedir(self, *args, **ambiente):
        env = dict(os.environ, CREW_STATE_DIR=self.estado, **ambiente)
        feito = subprocess.run([sys.executable, CREW, "avise", *args], capture_output=True, text=True, encoding="utf-8", env=env, timeout=LIMITE)
        return feito.returncode, json.loads(feito.stdout)

    def caixa(self):
        try:
            with open(os.path.join(self.estado, "_chief", "chief.inbox"), encoding="utf-8") as f:
                return f.read().splitlines()
        except OSError:
            return []

    def esperar(self, pronto):
        fim = time.time() + LIMITE
        while not pronto():
            self.assertLess(time.time(), fim, "não aconteceu a tempo")
            time.sleep(0.05)

    def python(self, codigo):
        return ["--", sys.executable, "-c", codigo]

    def test_volta_na_hora_e_avisa_uma_vez_quando_acaba(self):
        porta = os.path.join(self.estado, "porta")
        codigo = "import os,time\nwhile not os.path.exists(%r): time.sleep(0.02)\nprint('42 testes ok')" % porta
        rc, dados = self.pedir("--nome", "suíte do vídeo", *self.python(codigo))
        self.assertEqual((rc, dados["ok"]), (0, True))
        self.assertEqual(self.caixa(), [])
        open(porta, "w").close()
        self.esperar(self.caixa)
        self.esperar(lambda: not self.avise.fichas())
        self.assertEqual(len(self.caixa()), 1)
        self.assertRegex(self.caixa()[0], r"^\[time\] acabou: suíte do vídeo — deu certo em \d+ s\. Final: 42 testes ok\. Log: ")

    def test_falha_chega_com_o_codigo(self):
        self.pedir("--nome", "CI", *self.python("raise SystemExit(7)"))
        self.esperar(self.caixa)
        self.assertIn("CI — FALHOU (código 7)", self.caixa()[0])

    def test_comando_que_nao_existe_tambem_avisa(self):
        self.pedir("--nome", "x", "--", "comando-que-nao-existe")
        self.esperar(self.caixa)
        self.assertIn("x — não abriu", self.caixa()[0])

    def test_o_que_nao_acaba_e_cortado_e_avisado(self):
        self.pedir("--nome", "preso", "--limite", "0.005", *self.python("import time; time.sleep(600)"))
        self.esperar(self.caixa)
        self.assertIn("preso — CORTADO no limite", self.caixa()[0])

    def test_vigia_avisa_se_quem_esperava_morreu(self):
        _, dados = self.pedir("--nome", "render", *self.python("import time; time.sleep(5)"))
        self.esperar(lambda: self.avise.fichas()[0]["pid"])
        self.avise.rodada()
        self.assertEqual(self.caixa(), [])
        os.kill(dados["pid"], signal.SIGKILL)
        self.esperar(lambda: not os.path.exists("/proc/%d/exe" % dados["pid"]) or not crew.module("crew_causa").vivo(dados["pid"]))
        self.avise.rodada()
        self.avise.rodada()
        self.assertEqual(len(self.caixa()), 1)
        self.assertIn("render — MORREU sem terminar", self.caixa()[0])

    def test_recusa_worker_e_pedido_vazio(self):
        self.assertEqual(self.pedir("--", "true", CREW_AGENT_NAME="home-x")[0], 1)
        self.assertEqual(self.pedir("--nome", "x")[0], 1)
        self.assertEqual(self.pedir("--limite", "0", "--", "true")[0], 1)
        self.assertEqual(self.avise.fichas(), [])


if __name__ == "__main__":
    unittest.main()
