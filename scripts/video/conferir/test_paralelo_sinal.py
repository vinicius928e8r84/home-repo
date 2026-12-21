import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
FILHO = "import subprocess, sys; f = subprocess.Popen(['sleep', '300']); open(sys.argv[1], 'w').write(str(f.pid)); import time; time.sleep(300)"
COORDENADOR = """
import os, sys
from scripts.video.conferir import paralelo_exec, paralelo_plano
pasta, marca = sys.argv[1:3]
job = paralelo_plano.Job("fundo", ("fundo",), "")
iniciar = lambda j: paralelo_exec.Processo(j, [], [sys.executable, "-c", {filho!r}, marca], pasta)
paralelo_exec.executar([job], 1, iniciar)
""".format(filho=FILHO)


def vivos(pasta):
    saida = subprocess.run(["ps", "-eo", "pid,args"], capture_output=True, text=True, check=False).stdout
    return [linha for linha in saida.splitlines() if pasta in linha and "ps -eo" not in linha]


class Sinal(unittest.TestCase):
    def provar(self, sinal):
        with tempfile.TemporaryDirectory() as pasta:
            marca = os.path.join(pasta, "pronto")
            coordenador = subprocess.Popen([sys.executable, "-c", COORDENADOR, pasta, marca], cwd=RAIZ, env={**os.environ, "PYTHONPATH": str(RAIZ)}, stderr=subprocess.DEVNULL)
            try:
                for _ in range(200):
                    if os.path.exists(marca) and Path(marca).read_text():
                        break
                    time.sleep(0.1)
                self.assertTrue(os.path.exists(marca))
                neto = int(Path(marca).read_text())
                self.assertTrue(vivos(pasta))
                coordenador.send_signal(sinal)
                coordenador.wait(timeout=20)
                for _ in range(50):
                    if not vivos(pasta):
                        break
                    time.sleep(0.1)
                self.assertEqual([], vivos(pasta))
                self.assertFalse(Path(f"/proc/{neto}").exists() and "sleep" in Path(f"/proc/{neto}/cmdline").read_text())
            finally:
                coordenador.kill()
                subprocess.run(["pkill", "-f", pasta], check=False)

    def test_mutante_ctrl_c_no_coordenador_nao_deixa_filho_vivo(self):
        self.provar(signal.SIGINT)

    def test_mutante_kill_no_coordenador_nao_deixa_filho_vivo(self):
        self.provar(signal.SIGTERM)


if __name__ == "__main__":
    unittest.main()
