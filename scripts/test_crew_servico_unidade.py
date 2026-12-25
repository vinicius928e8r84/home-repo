import os
import shlex
import shutil
import subprocess
import types
import unittest
from unittest import mock

from scripts.test_crew import CHIEF, CrewCase

SEGREDO = "valor-inventado-que-nao-pode-sair"


class Unidade(CrewCase):
    def setUp(self):
        super().setUp()
        self.servico = self.crew.module("crew_servico")
        self.feitos = []
        self.linger = "yes\n"
        self.servico.executar = self.executar
        self.servico.falta = lambda: None
        os.environ.update(CREW_CHIEF_AQUI="1", CREW_STATE_FILE="/tmp/estado-de-worker.json", CREW_AGENT_NAME="t-job", GH_TOKEN=SEGREDO)

    def executar(self, comando):
        self.feitos.append(" ".join(comando))
        return self.linger if comando[0] == "loginctl" else ""

    def texto(self):
        return self.servico.unidade(dict(os.environ))

    def linhas(self, chave):
        return [linha.split("=", 1)[1] for linha in self.texto().splitlines() if linha.startswith(chave + "=")]

    def caminho(self):
        return os.path.join(self.home, ".config", "systemd", "user", "time-vigia.service")

    def pedir(self, acao, dry_run=False):
        return self.servico.comando(types.SimpleNamespace(acao=acao, dry_run=dry_run))

    def test_o_systemd_religa_sempre_e_sem_desistir(self):
        self.assertEqual(self.linhas("Restart"), ["always"])
        self.assertEqual(self.linhas("StartLimitIntervalSec"), ["0"])
        self.assertLessEqual(int(self.linhas("RestartSec")[0]), 10)

    def test_religar_o_vigia_nao_derruba_o_que_ele_abriu(self):
        self.assertEqual(self.linhas("KillMode"), ["process"])

    def test_a_guarda_do_chief_reconhece_o_servico_como_vigia(self):
        linha = " ".join(shlex.split(self.linhas("ExecStart")[0]))
        coracao = self.crew.module("crew_coracao")
        coracao.linha_de_comando = lambda pid: linha
        self.assertTrue(coracao.e_o_vigia(1))

    def test_o_ambiente_leva_a_sessao_e_nunca_o_painel_o_worker_ou_um_segredo(self):
        texto = self.texto()
        self.assertIn('Environment="CREW_HERDR_SESSION=test"', texto)
        self.assertIn('Environment="CREW_CHIEF_AQUI=1"', texto)
        self.assertIn('Environment="PATH=', texto)
        for fora in ("HERDR_PANE_ID", CHIEF, "HERDR_ENV", "CREW_STATE_FILE", "CREW_AGENT_NAME", SEGREDO):
            self.assertNotIn(fora, texto)

    def test_valor_com_porcento_aspas_e_barra_chega_inteiro(self):
        self.assertEqual(self.servico.escapar('a%b"c\\d'), 'a%%b\\"c\\\\d')

    def test_sem_sessao_do_herdr_recusa(self):
        with mock.patch.dict(os.environ), self.assertRaises(self.crew.Fail):
            os.environ.pop("CREW_HERDR_SESSION")
            os.environ.pop("HERDR_SESSION", None)
            self.pedir("instalar")

    def test_dry_run_mostra_tudo_e_nao_faz_nada(self):
        visto = self.pedir("instalar", dry_run=True)
        self.assertEqual(self.feitos, [])
        self.assertFalse(os.path.exists(self.caminho()))
        self.assertEqual(visto["arquivo"], self.crew.posix(self.caminho()))
        self.assertIn("Restart=always", visto["unidade"])
        self.assertIn("systemctl --user enable time-vigia.service", visto["comandos"])

    def test_instalar_grava_liga_e_diz_o_que_fez(self):
        visto = self.pedir("instalar")
        with open(self.caminho(), encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines(), visto["unidade"])
        self.assertEqual(self.feitos[:3], visto["comandos"])
        self.assertEqual(visto["comandos"], ["systemctl --user daemon-reload", "systemctl --user enable time-vigia.service",
                                             "systemctl --user restart time-vigia.service"])
        self.assertNotIn("aviso", visto)

    def test_sem_linger_avisa_que_o_servico_para_com_o_ultimo_login(self):
        self.linger = "no\n"
        self.assertIn("enable-linger", self.pedir("instalar")["aviso"])

    def test_desinstalar_desliga_e_apaga(self):
        self.pedir("instalar")
        self.feitos.clear()
        self.assertTrue(self.pedir("desinstalar", dry_run=True)["dry_run"])
        self.assertTrue(os.path.exists(self.caminho()))
        visto = self.pedir("desinstalar")
        self.assertEqual(self.feitos, ["systemctl --user disable --now time-vigia.service", "systemctl --user daemon-reload"])
        self.assertFalse(os.path.exists(self.caminho()))
        self.assertTrue(visto["ok"])

    def test_desinstalar_sem_ter_instalado_nao_chama_o_systemd(self):
        self.assertIn("nada", self.pedir("desinstalar")["nota"])
        self.assertEqual(self.feitos, [])

    def test_onde_o_servico_nao_cabe_o_instalador_recusa_antes_de_mexer(self):
        self.servico.falta = lambda: "sem systemctl"
        with self.assertRaises(self.crew.Fail):
            self.pedir("instalar")
        self.assertFalse(os.path.exists(self.caminho()))

    @unittest.skipUnless(shutil.which("systemd-analyze"), "precisa do systemd-analyze")
    def test_o_systemd_aceita_a_unidade(self):
        os.makedirs(os.path.dirname(self.caminho()))
        with open(self.caminho(), "w", encoding="utf-8") as f:
            f.write(self.texto())
        feito = subprocess.run(["systemd-analyze", "--user", "verify", self.caminho()], capture_output=True, text=True, check=False,
                               env=dict(os.environ, XDG_RUNTIME_DIR=self.tmp))
        self.assertEqual((feito.returncode, [linha for linha in feito.stderr.splitlines() if "time-vigia" in linha]), (0, []))


class OndeCabe(CrewCase):
    def test_recusa_worktree_e_maquina_que_nao_e_a_do_chief(self):
        servico = self.crew.module("crew_servico")
        with mock.patch.object(servico.shutil, "which", return_value="/usr/bin/systemctl"), mock.patch.object(servico.os.path, "isfile", return_value=False):
            self.assertIsNone(servico.falta())
            with mock.patch.dict(os.environ, CREW_CHIEF_EM="vps"):
                self.assertIn("chief", servico.falta())
        with mock.patch.object(servico.shutil, "which", return_value="/usr/bin/systemctl"), mock.patch.object(servico.os.path, "isfile", return_value=True):
            self.assertIn("worktree", servico.falta())
        with mock.patch.object(servico.shutil, "which", return_value=None):
            self.assertIn("systemctl", servico.falta())


if __name__ == "__main__":
    unittest.main()
