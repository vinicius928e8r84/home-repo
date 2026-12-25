import os
import subprocess
import tempfile
import unittest
import uuid

AQUI = os.path.dirname(os.path.abspath(__file__))


class SoMeu(unittest.TestCase):
    def setUp(self):
        self.casa = tempfile.TemporaryDirectory()
        self.addCleanup(self.casa.cleanup)
        subprocess.run(["bash", os.path.join(AQUI, "cercado.sh")], check=True, env=dict(os.environ, HOME=self.casa.name))
        self.marca = "marca-" + uuid.uuid4().hex

    def abrir(self, agente):
        feito = subprocess.Popen(["python3", "-c", "import time; print(1, flush=True); time.sleep(60)", self.marca], env=dict(os.environ, CREW_AGENT_NAME=agente), stdout=subprocess.PIPE)
        self.addCleanup(feito.stdout.close)
        self.addCleanup(feito.wait)
        self.addCleanup(feito.kill)
        feito.stdout.readline()
        return feito

    def bash(self, comando, agente="pm-teste-a", concha="bash"):
        casa = self.casa.name
        ambiente = dict(os.environ, HOME=casa, BASH_ENV=casa + "/.sem-segredo", CREW_AGENT_NAME=agente, PATH=casa + "/.local/bin:" + os.environ["PATH"], CLAUDE_CODE_OAUTH_TOKEN="x")
        return subprocess.run([concha, "-c", comando], env=ambiente, capture_output=True, text=True)

    def test_processo_de_outro_agente_sobrevive_e_o_comando_e_recusado(self):
        for concha in ("bash", "sh"):
            meu, alheio = self.abrir("pm-teste-a"), self.abrir("pm-teste-b")
            feito = self.bash("pkill -f %s" % self.marca, concha=concha)
            self.assertEqual((feito.returncode, meu.poll(), alheio.poll()), (3, None, None), feito.stderr)
            self.assertIn(str(meu.pid), feito.stderr)
            meu.kill()
            alheio.kill()
            meu.wait()
            alheio.wait()

    def test_so_o_meu_para_e_a_propria_concha_continua(self):
        meu = self.abrir("pm-teste-a")
        feito = self.bash("pkill -9 -f %s; echo vivo" % self.marca)
        self.assertEqual((meu.wait(5), feito.stdout), (-9, "vivo\n"))

    def test_cada_agente_tem_a_sua_pasta_temporaria(self):
        pastas = [self.bash('echo "$TMPDIR ${CLAUDE_CODE_OAUTH_TOKEN:-sem}"', nome).stdout for nome in ("pm-teste-a", "pm-teste-b")]
        self.assertEqual(pastas, ["/tmp/de/pm-teste-a sem\n", "/tmp/de/pm-teste-b sem\n"])


if __name__ == "__main__":
    unittest.main()
