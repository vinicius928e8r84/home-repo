import contextlib
import io
import json
import os
import types
import unittest

from scripts.test_crew import CrewCase

VETADOS = ("claude-bridge/claude-opus-5-5:medium", "claude-bridge/claude-sonnet-5-5:high", "claude-bridge/claude-haiku-5-5:low",
           "anthropic/claude-opus-5.5:low", "claude-bridge/claude-opus-5-5-20261001:low", "openai-codex/gpt-5.5:high", "agy/claude-sonnet-5-5")
LIVRES = ("claude-bridge/claude-opus-5-6:low", "claude-bridge/claude-sonnet-5-6:medium", "opus", "fable", "agy/gemini-4-neon-medium", "openai-codex/astra-15-5:low")


class ModeloVetado(CrewCase):
    def rota(self, tipo=None, modelo=None):
        return self.crew.route_for(tipo, modelo)

    def com_roteamento(self, roteamento):
        real = self.crew.load
        self.crew.load = lambda nome: roteamento if nome == "model_routing.json" else real(nome)
        self.addCleanup(setattr, self.crew, "load", real)

    def test_recusa_qualquer_modelo_5_5_e_diz_o_que_usar(self):
        for modelo in VETADOS:
            with self.subTest(modelo), self.assertRaises(self.crew.Fail) as recusa:
                self.rota(modelo=modelo)
            self.assertEqual(recusa.exception.step, "route")
            self.assertIn("claude-opus-5-6:medium", recusa.exception.error)

    def test_deixa_passar_os_outros(self):
        for modelo in LIVRES:
            with self.subTest(modelo):
                self.assertTrue(self.rota(modelo=modelo)[0])

    def test_recusa_tambem_o_que_vier_escrito_no_roteamento(self):
        velho = dict(model="claude-bridge/claude-sonnet-5-5", thinking="medium")
        self.com_roteamento(dict(default="implement", routes=dict(implement=velho), on_request=dict(antigo=velho)))
        for tipo, modelo in ((None, None), ("implement", None), (None, "antigo")):
            with self.subTest(tipo=tipo, modelo=modelo), self.assertRaises(self.crew.Fail):
                self.rota(tipo, modelo)

    def test_o_spawn_para_antes_de_criar_qualquer_coisa(self):
        a = types.SimpleNamespace(repo="Test", task="novo", type=None, model="claude-bridge/claude-opus-5-5:medium", request="x", request_file=None, done="y",
                                  context=None, frente=None, host=None, dry_run=False, revisa=None, etapa=None, pr=None, triagem=None, outra_revisao_do_dono=None)
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(self.crew.Fail) as recusa:
            self.crew.cmd_spawn(a)
        self.assertEqual(recusa.exception.step, "route")
        self.assertFalse(os.path.exists(self.crew.meta_path("t-novo")))

    def test_nenhuma_rota_do_repositorio_nem_drill_usa_5_5(self):
        with open(os.path.join(self.crew.ROOT, "model_routing.json"), encoding="utf-8") as f:
            roteamento = json.load(f)
        for tipo in roteamento["routes"]:
            self.rota(tipo)
        for nome in roteamento["on_request"]:
            self.rota(modelo=nome)
        self.rota(modelo=self.crew.module("crew_drill").MODELO)
        do_chief = self.crew.module("crew_drill_chief").CONFIGURACAO
        self.rota(modelo="%s/%s:%s" % (do_chief["defaultProvider"], do_chief["defaultModel"], do_chief["defaultThinkingLevel"]))


if __name__ == "__main__":
    unittest.main()
