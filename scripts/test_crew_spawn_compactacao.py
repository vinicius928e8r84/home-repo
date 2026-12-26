import json
import os
import types
import unittest

from scripts import pi_falso
from scripts.test_crew import CrewCase
from scripts.test_crew_compactacao import janelas_do_pi
from scripts import test_crew_remote

DA_ROTA = "claude-bridge/claude-opus-5-6"
FORA_DO_ROTEAMENTO = "outro/modelo-de-400k"
JANELA_PEQUENA = "outro/modelo-de-128k"


class SpawnLocal(CrewCase):
    def setUp(self):
        super().setUp()
        for nome in ("PI_CODING_AGENT_DIR", "CREW_HOME"):
            os.environ.pop(nome, None)
        self.settings = os.path.join(self.home, ".pi", "agent", "settings.json")
        bin = os.path.join(self.tmp, "bin")
        pi_falso.instalar(bin, janelas_do_pi())
        os.environ["PATH"] = bin + os.pathsep + os.environ["PATH"]

    def spawn(self, model=None, dry_run=False):
        args = types.SimpleNamespace(repo="Test", task="job", type=None, model=model, request="do it", request_file=None, done="done",
                                     context=None, host="local", start_timeout=5, prompt_timeout=10, dry_run=dry_run)
        return self.crew.cmd_spawn(args)

    def escrever(self, texto):
        os.makedirs(os.path.dirname(self.settings), exist_ok=True)
        with open(self.settings, "w", encoding="utf-8") as f:
            f.write(texto)

    def ler(self):
        with open(self.settings, encoding="utf-8") as f:
            return f.read()

    def test_grava_o_override_do_modelo_da_rota_e_guarda_o_resto(self):
        self.escrever(json.dumps(dict(theme="dark", skills=["a"])))
        result = self.spawn()
        self.assertTrue(result["ok"])
        self.assertIn(DA_ROTA, result["compactacao"])
        settings = json.loads(self.ler())
        self.assertEqual((settings["theme"], settings["skills"]), ("dark", ["a"]))
        self.assertEqual(settings["compaction"]["modelOverrides"][DA_ROTA], dict(reserveTokens=850000))

    def test_nao_diz_nada_quando_o_override_ja_existe(self):
        antes = json.dumps(dict(compaction=dict(modelOverrides={DA_ROTA: dict(reserveTokens=850000)})))
        self.escrever(antes)
        result = self.spawn()
        self.assertNotIn("compactacao", result)
        self.assertEqual(self.ler(), antes)

    def test_modelo_fora_do_roteamento_so_avisa(self):
        result = self.spawn(model=FORA_DO_ROTEAMENTO + ":high")
        self.assertIn(FORA_DO_ROTEAMENTO, result["compactacao"])
        self.assertIn("não tem override", result["compactacao"])
        self.assertFalse(os.path.exists(self.settings))

    def test_modelo_de_janela_pequena_nao_ganha_override_nem_aviso(self):
        result = self.spawn(model=JANELA_PEQUENA + ":high")
        self.assertNotIn("compactacao", result)
        self.assertFalse(os.path.exists(self.settings))

    def test_settings_ilegivel_avisa_e_nao_apaga(self):
        self.escrever("{")
        result = self.spawn()
        self.assertTrue(result["ok"])
        self.assertIn("não consegui conferir", result["compactacao"])
        self.assertEqual(self.ler(), "{")

    def test_dry_run_nao_grava(self):
        result = self.spawn(dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse(os.path.exists(self.settings))


class SpawnRemoto(unittest.TestCase):
    def setUp(self):
        self.base = test_crew_remote.RemoteCrewTest("test_spawn_builds_the_worker_on_the_host")
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        pi_falso.instalar(self.base.vps + "/.local/share/crew/bin", janelas_do_pi())
        self.settings = self.base.vps + "/.local/share/crew/pi-agent/settings.json"

    def spawn(self, *extra):
        resultado, _ = self.base.crew("spawn", "home-repo", "toy", "--request", "x", "--done", "y", "--triagem", "fazer: teste", "--start-timeout", "20", *extra)
        self.assertTrue(resultado["ok"], resultado)
        return resultado

    def escrever(self, texto):
        os.makedirs(os.path.dirname(self.settings), exist_ok=True)
        with open(self.settings, "w", encoding="utf-8") as f:
            f.write(texto)

    def ler(self):
        with open(self.settings, encoding="utf-8") as f:
            return f.read()

    def test_grava_o_override_na_pasta_do_crew_do_host_e_guarda_o_resto(self):
        self.escrever(json.dumps(dict(packages=["npm:pi-claude-bridge"])))
        resultado = self.spawn()
        self.assertIn(DA_ROTA, resultado["compactacao"])
        settings = json.loads(self.ler())
        self.assertEqual(settings["packages"], ["npm:pi-claude-bridge"])
        self.assertEqual(settings["compaction"]["modelOverrides"][DA_ROTA], dict(reserveTokens=850000))

    def test_nao_diz_nada_quando_o_override_ja_existe(self):
        antes = json.dumps(dict(compaction=dict(modelOverrides={DA_ROTA: dict(reserveTokens=850000)})))
        self.escrever(antes)
        self.assertNotIn("compactacao", self.spawn())
        self.assertEqual(self.ler(), antes)

    def test_modelo_fora_do_roteamento_so_avisa(self):
        resultado = self.spawn("--model", FORA_DO_ROTEAMENTO + ":high")
        self.assertIn("não tem override", resultado["compactacao"])
        self.assertFalse(os.path.exists(self.settings))

    def test_modelo_de_janela_pequena_nao_ganha_override_nem_aviso(self):
        self.assertNotIn("compactacao", self.spawn("--model", JANELA_PEQUENA + ":high"))
        self.assertFalse(os.path.exists(self.settings))

    def test_settings_ilegivel_avisa_e_nao_apaga(self):
        self.escrever("{")
        resultado = self.spawn()
        self.assertIn("não consegui conferir", resultado["compactacao"])
        self.assertEqual(self.ler(), "{")

    def test_dry_run_nao_toca_no_host(self):
        resultado, _ = self.base.crew("spawn", "home-repo", "toy", "--request", "x", "--done", "y", "--triagem", "fazer: teste", "--dry-run")
        self.assertTrue(resultado["dry_run"])
        self.assertFalse(os.path.exists(self.settings))


if __name__ == "__main__":
    unittest.main()
