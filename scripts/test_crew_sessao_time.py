import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import types
import unittest
from unittest import mock

from scripts.crew_pasta import ambiente_isolado, pasta_temporaria
from scripts.test_crew_nome_time import carregar_crew

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
BASH = shutil.which("bash")
RESPOSTA = dict(result=dict(workspaces=[], workspace=dict(workspace_id="w5"), pane=dict(pane_id="w5:p1")))


def workspace_criado(crew, **ambiente):
    pedidos = []

    def herdr(_step, *args):
        pedidos.append(args)
        return RESPOSTA
    with mock.patch.dict(os.environ, ambiente, clear=True), mock.patch.object(crew, "herdr", herdr):
        crew.crew_workspace()
    return pedidos[1][pedidos[1].index("--label") + 1]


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

    def sessoes(self):
        return [palavras[2] for _, palavras in self.comandos]

    def test_o_worker_sem_sessao_no_meta_segue_na_sessao_crew(self):
        crew, _ = self.carregar()
        crew.herdr("tell", "pane", "send-text", "@vps:w1:p2", "oi")
        crew.pane_info("@vps:w1:p2")
        self.assertEqual(self.sessoes(), ["crew", "crew"])
        self.assertEqual(self.comandos[0][1][3:], ["pane", "send-text", "w1:p2", "oi"])

    def test_o_worker_acha_a_sessao_gravada_no_painel_do_meta(self):
        crew, _ = self.carregar()
        crew.herdr("read", "pane", "read", "@vps:time/w1:p3")
        crew.herdr("read", "pane", "read", "@vps:crew/w1:p4")
        self.assertEqual(self.sessoes(), ["time", "crew"])
        self.assertEqual([palavras[5] for _, palavras in self.comandos], ["w1:p3", "w1:p4"])

    def test_o_mesmo_painel_nas_duas_sessoes_vai_cada_um_a_sua(self):
        crew, _ = self.carregar()
        crew.herdr("close", "pane", "close", "@vps:w1:p2")
        crew.herdr("close", "pane", "close", "@vps:time/w1:p2")
        self.assertEqual([(palavras[2], palavras[5]) for _, palavras in self.comandos], [("crew", "w1:p2"), ("time", "w1:p2")])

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
        self.assertEqual(remoto.no_host("vps", remoto.SESSION, "w1:p2"), "@vps:outra/w1:p2")
        crew.herdr("tell", "pane", "send-keys", "@vps:w1:p2", "enter")
        self.assertEqual(self.sessoes(), ["crew"])

    def test_o_worker_no_host_na_sessao_crew_fica_no_workspace_crew(self):
        os.environ["TIME_REMOTE_SESSION"] = "crew"
        _, remoto = self.carregar()
        meta = dict(name="home-t", session=remoto.SESSION, worktree="/w", remote_state_file="/s")
        remoto.workspace_tab("vps", "/home/f", meta, "/home/f/.local/share/crew/bin/herdr")
        criar = self.comandos[1][1]
        self.assertEqual((self.sessoes()[1], criar[criar.index("--label") + 1]), ("crew", "crew"))

    def test_o_workspace_segue_a_sessao_do_herdr(self):
        crew, _ = self.carregar()
        casos = [(dict(CREW_HERDR_SESSION="time"), "time"), (dict(CREW_HERDR_SESSION="crew"), "crew"), (dict(HERDR_ENV="1", HERDR_SESSION="time"), "time"),
                 (dict(HERDR_ENV="1", HERDR_SESSION="crew"), "crew"), (dict(HERDR_ENV="1"), "time"), (dict(CREW_HERDR_SESSION="drill-1"), "time")]
        self.assertEqual([workspace_criado(crew, **ambiente) for ambiente, _ in casos], [rotulo for _, rotulo in casos])


class SessaoNoPcENoMac(unittest.TestCase):
    def setUp(self):
        ambiente_isolado(self)
        self.crew = carregar_crew()
        self.frota = self.crew.module("crew_frota")

    def ambiente_do_repasse(self, argv):
        vistos = {}

        def rodar(comando, env=None, **_):
            vistos.update(env=env)
            return subprocess.CompletedProcess(comando, 0, '{"ok": true}', "")
        with mock.patch("sys.stdin", io.StringIO(json.dumps({"argv": argv}))), mock.patch.object(self.frota.subprocess, "run", rodar):
            self.frota.pela_vps(types.SimpleNamespace())
        return vistos["env"]

    def test_o_que_a_vps_repassa_ao_pc_e_ao_mac_segue_na_sessao_crew_deles(self):
        for argv in (["spawn", "--host=local", "--", "home-repo", "x"], ["tell", "--", "pc-x", "oi"], ["retomar", "--", "pc-x"]):
            env = self.ambiente_do_repasse(argv)
            self.assertEqual((env["CREW_HERDR_SESSION"], env["TIME_HERDR_SESSION"]), ("crew", "crew"), argv)

    def test_o_spawn_e_a_retomada_no_pc_e_no_mac_seguem_no_workspace_crew(self):
        env = self.ambiente_do_repasse(["spawn", "--host=local", "--", "home-repo", "x"])
        self.assertEqual(workspace_criado(self.crew, **env), "crew")


def bloco_da_unidade():
    with open(os.path.join(SCRIPTS, "vps-setup.sh"), encoding="utf-8") as f:
        linhas = f.read().splitlines()
    inicio = next(i for i, linha in enumerate(linhas) if linha.startswith('step "systemd user service time-herdr'))
    fim = next(i for i in range(inicio + 1, len(linhas)) if linhas[i].startswith("step "))
    return "\n".join(linhas[inicio + 1:fim])


@unittest.skipUnless(BASH, "bash is not installed")
class UnidadeDaVps(unittest.TestCase):
    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-unidade-").replace("\\", "/")
        self.casa = self.tmp + "/casa"
        self.bin = self.tmp + "/bin"
        self.log = self.tmp + "/log"
        self.unidades = self.casa + "/.config/systemd/user"
        os.makedirs(self.unidades)
        os.makedirs(self.casa + "/crew/bin")
        os.makedirs(self.bin)
        self.script(self.bin + "/systemctl", 'echo "systemctl $*" >> "%s"' % self.log)
        self.script(self.bin + "/loginctl", "echo yes")
        self.script(self.bin + "/herdr", 'echo "status: running"')

    def script(self, caminho, corpo):
        with open(caminho, "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/usr/bin/env bash\n" + corpo + "\n")
        os.chmod(caminho, os.stat(caminho).st_mode | stat.S_IEXEC)

    def rodar(self):
        preambulo = 'set -euo pipefail\nHOME="%s"\nCREW_HOME="%s/crew"\nHERDR="%s/herdr"\nSESSION=time\nUSER=factory\n' % (self.casa, self.casa, self.bin)
        env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"])
        feito = subprocess.run([BASH, "-c", preambulo + bloco_da_unidade()], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(feito.returncode, 0, feito.stdout + feito.stderr)
        with open(self.log, encoding="utf-8") as f:
            return f.read().splitlines()

    def test_cria_a_unidade_time_herdr_da_sessao_time(self):
        chamadas = self.rodar()
        with open(self.unidades + "/time-herdr.service", encoding="utf-8") as f:
            unidade = f.read()
        self.assertIn("Environment=HERDR_SESSION=time\n", unidade)
        self.assertIn("\nOOMPolicy=continue\n", unidade)
        self.assertIn("/crew/bin/crew-herdr-run %s/herdr time\n" % self.bin, unidade)
        self.assertIn("systemctl --user enable time-herdr.service", chamadas)
        self.assertIn("systemctl --user start time-herdr.service", chamadas)
        self.assertNotIn("crew-herdr.service", " ".join(chamadas))

    def test_desliga_e_para_a_crew_herdr_antes_de_subir_a_time_herdr(self):
        with open(self.unidades + "/crew-herdr.service", "w", encoding="utf-8") as f:
            f.write("[Service]\n")
        chamadas = self.rodar()
        parar = chamadas.index("systemctl --user disable --now crew-herdr.service")
        self.assertLess(parar, chamadas.index("systemctl --user start time-herdr.service"))
        self.assertNotIn("systemctl --user start crew-herdr.service", chamadas)
        self.assertNotIn("systemctl --user enable crew-herdr.service", chamadas)


if __name__ == "__main__":
    unittest.main()
