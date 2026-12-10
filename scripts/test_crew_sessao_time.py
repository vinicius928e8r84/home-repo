import json
import os
import shlex
import types
import unittest
from unittest import mock

from scripts.crew_pasta import ambiente_isolado, pasta_temporaria
from scripts.test_crew_nome_time import carregar_crew

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
RESPOSTA = dict(result=dict(workspaces=[], workspace=dict(workspace_id="w5"), pane=dict(pane_id="w5:p1")))


class SessaoDoWorkerNoHost(unittest.TestCase):
    def setUp(self):
        ambiente_isolado(self)
        self.estado = pasta_temporaria(self, "crew-sessao-")
        os.environ["CREW_STATE_DIR"] = self.estado
        self.comandos = []

    def carregar(self):
        crew = carregar_crew()
        remoto = crew.remote()
        patch = mock.patch.object(remoto, "ssh", self.ssh)
        patch.start()
        self.addCleanup(patch.stop)
        return crew, remoto

    def ssh(self, host, comando, step="remote", stdin=None):
        self.comandos.append((host, shlex.split(comando)))
        return json.dumps(RESPOSTA)

    def worker(self, crew, nome, painel, started="2026-12-10T10:00:00+00:00", **extra):
        os.makedirs(os.path.join(self.estado, nome))
        crew.write_meta(dict(name=nome, pane=painel, host="vps", started=started, **extra))

    def sessoes(self):
        return [palavras[2] for _, palavras in self.comandos]

    def test_o_worker_sem_sessao_no_meta_segue_na_sessao_crew(self):
        crew, _ = self.carregar()
        self.worker(crew, "home-velho", "@vps:w1:p2")
        crew.herdr("tell", "pane", "send-text", "@vps:w1:p2", "oi")
        crew.pane_info("@vps:w1:p2")
        self.assertEqual(self.sessoes(), ["crew", "crew"])
        self.assertEqual(self.comandos[0][1][3:], ["pane", "send-text", "w1:p2", "oi"])

    def test_o_worker_acha_a_sessao_gravada_no_meta(self):
        crew, _ = self.carregar()
        self.worker(crew, "home-novo", "@vps:w1:p3", session="time")
        self.worker(crew, "home-antigo", "@vps:w1:p4", session="crew")
        crew.herdr("read", "pane", "read", "@vps:w1:p3")
        crew.herdr("read", "pane", "read", "@vps:w1:p4")
        self.assertEqual(self.sessoes(), ["time", "crew"])

    def test_um_painel_sem_worker_vai_a_sessao_crew(self):
        crew, _ = self.carregar()
        crew.herdr("pane", "pane", "get", "@vps:w9:p9")
        self.assertEqual(self.sessoes(), ["crew"])

    def test_o_mesmo_painel_reusado_na_sessao_time_segue_o_worker_mais_novo(self):
        crew, _ = self.carregar()
        self.worker(crew, "home-fechado", "@vps:w1:p2", closed="2026-12-10T09:00:00+00:00")
        self.worker(crew, "home-esquecido", "@vps:w1:p2", started="2026-12-09T10:00:00+00:00")
        self.worker(crew, "home-novo", "@vps:w1:p2", session="time")
        crew.herdr("close", "pane", "close", "@vps:w1:p2")
        self.assertEqual(self.sessoes(), ["time"])

    def test_o_worker_novo_grava_time_no_meta_e_abre_a_aba_no_workspace_time(self):
        _, remoto = self.carregar()
        a = types.SimpleNamespace(repo="home-repo", type="implement", done="feito")
        job = dict(repo=dict(path="~/home-repo"), task="t", name="home-t", host="vps", model="m", level="high", request="r")
        meta = remoto.describe(a, job, "/home/f")
        self.assertEqual(meta["session"], "time")
        remoto.workspace_tab("vps", "/home/f", meta, "/home/f/.local/share/crew/bin/herdr")
        self.assertEqual(self.sessoes(), ["time", "time", "time"])
        criar = self.comandos[1][1]
        self.assertEqual(criar[3:5], ["workspace", "create"])
        self.assertEqual(criar[criar.index("--label") + 1], "time")
        self.assertEqual(self.comandos[2][1][3:5], ["tab", "create"])

    def test_a_variavel_da_sessao_remota_escolhe_a_dos_novos_e_nao_a_dos_antigos(self):
        os.environ["TIME_REMOTE_SESSION"] = "outra"
        crew, remoto = self.carregar()
        self.assertEqual(remoto.SESSION, "outra")
        self.worker(crew, "home-velho", "@vps:w1:p2")
        crew.herdr("tell", "pane", "send-keys", "@vps:w1:p2", "enter")
        self.assertEqual(self.sessoes(), ["crew"])

    def test_o_workspace_dos_workers_se_chama_time(self):
        crew, _ = self.carregar()
        self.assertEqual(crew.CREW_WORKSPACE, "time")


if __name__ == "__main__":
    unittest.main()
