import json
import os
import stat
import types
import unittest

from scripts import crew_agy
from scripts.crew_pasta import pasta_temporaria
from scripts.test_crew import CrewCase


class AbreAbaDoAgy(CrewCase):

    def spawn(self, model):
        args = types.SimpleNamespace(repo="Test", task="job", type=None, model=model, request="do it", request_file=None, done="done",
                                     context=None, host="local", start_timeout=5, prompt_timeout=10, dry_run=False)
        return self.crew.cmd_spawn(args)

    def pane_run(self, step, *args):
        self.herdr.launched[args[2]] = args[3]
        self.herdr.write_state(args[2], "working", 0)
        return {}

    def test_agy_model_opens_the_wrapper_with_the_request_in_a_file(self):
        self.herdr.handlers[("pane", "run")] = self.pane_run
        result = self.spawn("agy/gemini-4-neon-medium")
        launched = self.herdr.launched[result["pane"]]
        self.assertIn("crew_agy.py", launched)
        self.assertIn("--modelo gemini-4-neon-medium", launched)
        self.assertNotIn("pi --session-id", launched)
        pedido = os.path.join(os.path.dirname(result["state_file"]), "pedido.md")
        self.assertIn("do it", open(pedido, encoding="utf-8").read())

    def test_other_models_still_open_pi(self):
        result = self.spawn("opus")
        self.assertIn("pi --session-id", self.herdr.launched[result["pane"]])


    def test_an_agy_pane_is_not_flagged_as_a_lost_pi(self):
        self.add_worker(agent="agy", model="agy/gemini-helium-medium")
        self.watch()
        self.assertNotIn("not_pi", [e["kind"] for e in self.events()])


class RodaOAgy(unittest.TestCase):

    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-agy-")
        casa = os.path.join(self.tmp, "casa")
        os.makedirs(os.path.join(casa, "bin"))
        self.contador = os.path.join(self.tmp, "n")
        self.agy = os.path.join(casa, "bin", "agy")
        contas = crew_agy.agy_contas
        self.addCleanup(setattr, contas, "CONTAS", contas.CONTAS)
        contas.CONTAS = (casa, casa + "2")
        os.symlink(casa, casa + "2", target_is_directory=True)
        from unittest.mock import patch
        estado = patch.dict(os.environ, CREW_STATE_DIR=self.tmp)
        estado.start()
        self.addCleanup(estado.stop)

    def ler(self, pasta, nome):
        with open(os.path.join(pasta, nome), encoding="utf-8") as f:
            return f.read()

    def roda(self, respostas, atraso=0):
        corpo = "".join("if [ $n = %d ]; then echo '%s'; fi\n" % (i + 1, r) for i, r in enumerate(respostas))
        with open(self.agy, "w") as f:
            f.write("#!/bin/sh\nn=$(($(cat %s 2>/dev/null || echo 0)+1)); echo $n > %s\nsleep %s\n%s" % (self.contador, self.contador, atraso, corpo))
        os.chmod(self.agy, os.stat(self.agy).st_mode | stat.S_IEXEC)
        pasta = os.path.join(self.tmp, "w")
        os.makedirs(pasta)
        crew_agy.main(["--estado", os.path.join(pasta, "state.json"), "--pasta", pasta, "--worktree", self.tmp, "--modelo", "m", "--pedido", "p.md"])
        return pasta

    def test_final_answer_becomes_the_report_and_state_goes_idle(self):
        pasta = self.roda(['{"event":"result","result":{"response":"feito"}}'])
        self.assertEqual(self.ler(pasta, "report.md"), "feito")
        estado = json.loads(self.ler(pasta, "state.json"))
        self.assertEqual((estado["state"], estado["turns"], estado["pid"]), ("idle", 1, None))
        self.assertIn("result", self.ler(pasta, "saida.jsonl"))

    def test_troca_por_cota(self):
        erro = ('AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): Individual quota reached. Resets in 58h18m39s.","error_code":429}\n'
                '{"event":"result","result":{"status":"ERROR","error":"Individual quota reached. Resets in 58h18m39s","response":"parcial"}}')
        pasta = self.roda([erro, '{"event":"result","result":{"status":"SUCCESS","response":"ok"}}'])
        self.assertEqual(self.ler(pasta, "report.md"), "ok")
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "agy-1.reset")))

    def test_erro_de_rede_nao_troca_por_429_na_resposta(self):
        resposta = "Implementei a troca no 429 (Resets in 95h0m0s)"
        pasta = self.roda([json.dumps({"event": "result", "result": {"status": "ERROR", "error": "connection reset by peer", "response": resposta}})])
        self.assertEqual(self.ler(pasta, "report.md"), resposta)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "agy-1.reset")))

    def test_linha_solteira_nao_e_erro_de_cota(self):
        pasta = self.roda(['tentativa recebeu 429\n{"event":"result","result":{"status":"ERROR","error":"falha","response":"pare"}}'])
        self.assertEqual(self.ler(pasta, "report.md"), "pare")

    def test_passing_model_error_is_retried(self):
        pasta = self.roda(['{"event":"result","result":{"status":"ERROR","response":"invalid model selection"}}', '{"event":"result","result":{"response":"ok"}}'])
        self.assertEqual(self.ler(pasta, "report.md"), "ok")

    def test_success_quoting_the_phrase_runs_once(self):
        self.roda(['{"event":"result","result":{"status":"SUCCESS","response":"invalid model selection"}}'] * 3)
        with open(self.contador) as f:
            self.assertEqual(f.read().strip(), "1")

    def test_heartbeat_moves_while_the_agy_is_silent(self):
        crew_agy.BATIDA = 0.05
        self.addCleanup(setattr, crew_agy, "BATIDA", 30)
        batidas = []
        original = crew_agy.estado
        crew_agy.estado = lambda *a, **k: (batidas.append(a[1]), original(*a, **k))
        self.addCleanup(setattr, crew_agy, "estado", original)
        self.roda(['{"event":"result","result":{"response":"ok"}}'], atraso=0.6)
        self.assertGreaterEqual(batidas.count("working"), 4)
        self.assertEqual(batidas[-1], "idle")

    def test_no_result_line_still_leaves_a_report(self):
        pasta = self.roda(['{"event":"x"}'] * 3)
        self.assertIn("saida.jsonl", self.ler(pasta, "report.md"))


if __name__ == "__main__":
    unittest.main()
