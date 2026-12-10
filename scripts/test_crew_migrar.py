import importlib.util
import json
import os
import shutil
import subprocess
import unittest

from scripts.crew_pasta import ambiente_isolado, pasta_temporaria
from scripts.test_crew_cota import HARNESS as HARNESS_DA_COTA, PONTE_SO_SEMANA

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPTS)
LIB_DO_CHIEF = os.path.join(ROOT, ".pi", "extensions", "lib", "crew-chief.ts")
COTA = os.path.join(ROOT, ".pi", "extensions", "crew-cota.ts")
NODE = shutil.which("node")
HARNESS_DO_CHIEF = """
const { pathToFileURL } = await import("node:url");
const lib = await import(pathToFileURL(process.argv[2]).href);
console.log(JSON.stringify(lib.chiefDir(process.argv[3])));
"""


def carregar_crew(scripts=SCRIPTS):
    spec = importlib.util.spec_from_file_location("crew_migrado", os.path.join(scripts, "crew.py"))
    crew = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(crew)
    return crew


def gravar(caminho, texto):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(texto)


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def sem_pasta_no_ambiente():
    return {k: v for k, v in os.environ.items() if not k.startswith(("CREW_", "TIME_"))}


class PastaDoEstado(unittest.TestCase):
    def setUp(self):
        self.casa = pasta_temporaria(self, "crew-casa-")
        ambiente_isolado(self)
        os.makedirs(os.path.join(self.casa, "scripts"))
        shutil.copy(os.path.join(SCRIPTS, "crew.py"), os.path.join(self.casa, "scripts", "crew.py"))

    def test_sem_state_time_o_crew_py_usa_state_crew(self):
        os.makedirs(os.path.join(self.casa, "state", "crew"))
        self.assertEqual(carregar_crew(os.path.join(self.casa, "scripts")).STATE, os.path.join(self.casa, "state", "crew"))

    def test_com_state_time_o_crew_py_usa_state_time(self):
        os.makedirs(os.path.join(self.casa, "state", "crew"))
        os.makedirs(os.path.join(self.casa, "state", "time"))
        self.assertEqual(carregar_crew(os.path.join(self.casa, "scripts")).STATE, os.path.join(self.casa, "state", "time"))

    def test_a_variavel_vale_mais_que_a_pasta(self):
        os.makedirs(os.path.join(self.casa, "state", "time"))
        os.environ["CREW_STATE_DIR"] = os.path.join(self.casa, "outra")
        self.assertEqual(carregar_crew(os.path.join(self.casa, "scripts")).STATE, os.path.join(self.casa, "outra"))


@unittest.skipUnless(NODE, "node is not installed")
class PastaDoEstadoNasExtensoes(unittest.TestCase):
    def setUp(self):
        self.casa = pasta_temporaria(self, "crew-casa-")
        gravar(os.path.join(self.casa, "scripts", "crew.py"), "")

    def node(self, harness, *argv, **ambiente):
        arquivo = os.path.join(self.casa, "harness.mjs")
        gravar(arquivo, harness)
        env = dict(sem_pasta_no_ambiente(), **ambiente)
        feito = subprocess.run([NODE, arquivo, *argv], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(feito.returncode, 0, feito.stderr)
        return json.loads(feito.stdout.strip().splitlines()[-1])

    def test_a_pasta_do_chief_fica_em_state_crew_sem_state_time(self):
        self.assertEqual(self.node(HARNESS_DO_CHIEF, LIB_DO_CHIEF, self.casa), os.path.join(self.casa, "state", "crew", "_chief"))

    def test_a_pasta_do_chief_fica_em_state_time_quando_ela_existe(self):
        os.makedirs(os.path.join(self.casa, "state", "time"))
        self.assertEqual(self.node(HARNESS_DO_CHIEF, LIB_DO_CHIEF, self.casa), os.path.join(self.casa, "state", "time", "_chief"))

    def test_a_cota_vai_para_state_crew_sem_state_time(self):
        self.node(HARNESS_DA_COTA, EXTENSION=COTA, PI_CWD=self.casa, RESPOSTAS=json.dumps([PONTE_SO_SEMANA]))
        self.assertTrue(os.path.isfile(os.path.join(self.casa, "state", "crew", "_cota.json")))

    def test_a_cota_vai_para_state_time_quando_ela_existe(self):
        os.makedirs(os.path.join(self.casa, "state", "time"))
        self.node(HARNESS_DA_COTA, EXTENSION=COTA, PI_CWD=self.casa, RESPOSTAS=json.dumps([PONTE_SO_SEMANA]))
        self.assertTrue(os.path.isfile(os.path.join(self.casa, "state", "time", "_cota.json")))
        self.assertFalse(os.path.exists(os.path.join(self.casa, "state", "crew")))


if __name__ == "__main__":
    unittest.main()
