import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from scripts.time_pasta import ambiente_isolado, pasta_temporaria
from scripts.test_crew_cota import HARNESS as HARNESS_DA_COTA, PONTE_SO_SEMANA

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPTS)
LIB_DO_CHIEF = os.path.join(ROOT, ".pi", "extensions", "lib", "time-chief.ts")
COTA = os.path.join(ROOT, ".pi", "extensions", "time-cota.ts")
NODE = shutil.which("node")
HARNESS_DO_CHIEF = """
const { pathToFileURL } = await import("node:url");
const lib = await import(pathToFileURL(process.argv[2]).href);
console.log(JSON.stringify(lib.chiefDir(process.argv[3])));
"""


def carregar_crew(scripts=SCRIPTS):
    spec = importlib.util.spec_from_file_location("crew_migrado", os.path.join(scripts, "time_cli.py"))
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
        shutil.copy(os.path.join(SCRIPTS, "time_cli.py"), os.path.join(self.casa, "scripts", "time_cli.py"))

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
        gravar(os.path.join(self.casa, "scripts", "time_cli.py"), "")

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


class MigrarEstado(unittest.TestCase):
    def setUp(self):
        self.casa = pasta_temporaria(self, "crew-casa-")
        ambiente_isolado(self)
        os.environ["CREW_STATE_DIR"] = os.path.join(self.casa, "nao-usada")
        self.crew = carregar_crew()
        self.migrar = self.crew.module("time_migrar")
        self.estado = os.path.join(self.casa, "state")
        self.velho, self.novo = os.path.join(self.estado, "crew"), os.path.join(self.estado, "time")

    def com_estado_velho(self):
        gravar(os.path.join(self.velho, "events.jsonl"), "{}\n")
        gravar(os.path.join(self.velho, "_chief", "chief.inbox"), "aviso\n")

    def test_a_troca_move_state_crew_para_state_time_e_deixa_o_nome_velho_como_link(self):
        self.com_estado_velho()
        feito = self.migrar.trocar(self.estado)
        self.assertTrue(feito["trocado"])
        self.assertEqual(ler(os.path.join(self.novo, "_chief", "chief.inbox")), "aviso\n")
        self.assertEqual(os.path.realpath(self.velho), os.path.realpath(self.novo))
        gravar(os.path.join(self.velho, "_cota.json"), "pelo caminho velho")
        self.assertEqual(ler(os.path.join(self.novo, "_cota.json")), "pelo caminho velho")

    def test_rodar_de_novo_nao_mexe_em_nada(self):
        self.com_estado_velho()
        self.migrar.trocar(self.estado)
        feito = self.migrar.trocar(self.estado)
        self.assertFalse(feito["trocado"])
        self.assertIn("já", feito["nota"])
        self.assertEqual(os.path.realpath(self.velho), os.path.realpath(self.novo))

    def test_sem_state_crew_nao_ha_o_que_trocar(self):
        feito = self.migrar.trocar(self.estado)
        self.assertFalse(feito["trocado"])
        self.assertFalse(os.path.exists(self.novo))

    def test_com_o_vigia_segurando_a_trava_a_troca_recusa_e_nada_muda(self):
        self.com_estado_velho()
        with open(os.path.join(self.velho, "watch.lock"), "a+b") as trava:
            self.assertTrue(self.crew.module("time_fila").tentar_travar(trava))
            with self.assertRaises(self.crew.Fail) as recusa:
                self.migrar.trocar(self.estado)
        self.assertIn("vigia", recusa.exception.error)
        self.assertFalse(os.path.islink(self.velho))
        self.assertFalse(os.path.exists(self.novo))

    def test_com_state_time_de_verdade_ao_lado_a_troca_recusa_e_nada_muda(self):
        self.com_estado_velho()
        gravar(os.path.join(self.novo, "events.jsonl"), "outro\n")
        with self.assertRaises(self.crew.Fail) as recusa:
            self.migrar.trocar(self.estado)
        self.assertIn("state/time", recusa.exception.error)
        self.assertEqual(ler(os.path.join(self.velho, "events.jsonl")), "{}\n")
        self.assertEqual(ler(os.path.join(self.novo, "events.jsonl")), "outro\n")

    def test_no_windows_o_link_e_uma_juncao(self):
        self.com_estado_velho()
        chamadas = []
        self.crew.run = lambda passo, argv, cwd=None: chamadas.append(argv) or ""
        with mock.patch.object(self.migrar, "WINDOWS", True):
            self.migrar.trocar(self.estado)
        self.assertEqual(chamadas, [["cmd", "/c", "mklink", "/J", self.velho, self.novo]])

    def test_se_o_link_falha_state_crew_volta_ao_lugar(self):
        self.com_estado_velho()

        def falha(passo, argv, cwd=None):
            raise self.crew.Fail(passo, "Acesso negado.")

        self.crew.run = falha
        with mock.patch.object(self.migrar, "WINDOWS", True), self.assertRaises(self.crew.Fail):
            self.migrar.trocar(self.estado)
        self.assertEqual(ler(os.path.join(self.velho, "events.jsonl")), "{}\n")
        self.assertFalse(os.path.lexists(self.novo))

    def test_o_comando_troca_a_pasta_state_do_repo(self):
        self.com_estado_velho()
        self.crew.ROOT = self.casa
        saida = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch.object(sys, "argv", ["time_cli.py", "migrar-estado"]), mock.patch("sys.stdout", saida), mock.patch("sys.stderr", saida):
            self.crew.main()
        saida.seek(0)
        self.assertTrue(json.loads(saida.read())["trocado"])
        self.assertEqual(os.path.realpath(self.velho), os.path.realpath(self.novo))


if __name__ == "__main__":
    unittest.main()
