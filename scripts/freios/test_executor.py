import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts.freios import executor

PASSA = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n"
FALHA = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.fail('deu ruim')\n"
TRAVA = "import time\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        time.sleep(300)\n"
FILHO_QUE_TRAVA = (
    "import subprocess\nimport sys\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
    "        filho = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])\n"
    "        open(__file__ + '.pid', 'w').write(str(filho.pid))\n        import time\n        time.sleep(300)\n"
)
NETO_EM_OUTRA_SESSAO = (
    "import subprocess\nimport sys\nimport time\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
    "        neto = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(40)'], start_new_session=True)\n"
    "        open(__file__ + '.pid', 'w').write(str(neto.pid))\n        time.sleep(300)\n"
)
MATA_O_PROPRIO_PROCESSO = (
    "import os\nimport signal\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
    "        os.kill(os.getpid(), signal.SIGKILL)\n"
)


class TesteDoExecutor(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.raiz = Path(self.pasta.name)
        (self.raiz / "pkg").mkdir()
        (self.raiz / "pkg" / "__init__.py").write_text("")

    def rodar(self, nome, conteudo, limite=60):
        (self.raiz / "pkg" / nome).write_text(conteudo)
        return executor.rodar_modulo(str(self.raiz), f"pkg/{nome}", limite)

    def test_modulo_que_passa(self):
        resultado = self.rodar("test_ok.py", PASSA)
        self.assertTrue(resultado.passou)
        self.assertTrue(os.path.exists(resultado.gravacao))

    def test_modulo_que_falha_traz_a_saida(self):
        resultado = self.rodar("test_ruim.py", FALHA)
        self.assertFalse(resultado.passou)
        self.assertIn("deu ruim", resultado.saida)

    def test_modulo_que_trava_e_morto_no_limite(self):
        inicio = time.monotonic()
        resultado = self.rodar("test_trava.py", TRAVA, limite=3)
        self.assertLess(time.monotonic() - inicio, 30)
        self.assertFalse(resultado.passou)
        self.assertIn("limite de 3 s", resultado.motivo)

    def test_neto_em_outra_sessao_segurando_o_cano_nao_trava_a_rodada(self):
        inicio = time.monotonic()
        resultado = self.rodar("test_neto.py", NETO_EM_OUTRA_SESSAO, limite=3)
        self.addCleanup(self.matar_neto, "test_neto.py")
        self.assertLess(time.monotonic() - inicio, 3 + 10)
        self.assertFalse(resultado.passou)
        self.assertIn("limite de 3 s", resultado.motivo)

    def matar_neto(self, nome):
        try:
            os.kill(int((self.raiz / "pkg" / f"{nome}.pid").read_text()), 9)
        except (OSError, ValueError):
            pass

    def test_o_limite_mata_tambem_os_processos_filhos(self):
        resultado = self.rodar("test_filho.py", FILHO_QUE_TRAVA, limite=3)
        self.assertIn("limite", resultado.motivo)
        pid = int((self.raiz / "pkg" / "test_filho.py.pid").read_text())
        time.sleep(0.5)
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_morte_por_sigkill_sem_limite_e_atribuida_a_memoria(self):
        resultado = self.rodar("test_memoria.py", MATA_O_PROPRIO_PROCESSO)
        self.assertFalse(resultado.passou)
        self.assertIn("memória", resultado.motivo)

    def test_rodar_todos_respeita_o_paralelo_e_devolve_todos(self):
        for numero in range(5):
            (self.raiz / "pkg" / f"test_{numero}.py").write_text(PASSA)
        caminhos = [f"pkg/test_{n}.py" for n in range(5)]
        resultados = list(executor.rodar_todos(str(self.raiz), caminhos, {"paralelo": 2, "limite": 60}))
        self.assertEqual(sorted(r.modulo for r in resultados), caminhos)
        self.assertTrue(all(r.passou for r in resultados))

    def test_ambiente_do_filho_tira_variaveis_do_git_e_poe_as_ferramentas_no_caminho(self):
        with mock.patch.dict(os.environ, {"GIT_DIR": "x", "PYTHONPATH": "/antigo"}):
            ambiente = executor.ambiente_do_filho()
        self.assertNotIn("GIT_DIR", ambiente)
        self.assertEqual(ambiente["PYTHONPATH"].split(os.pathsep), [str(executor.RAIZ_DAS_FERRAMENTAS), "/antigo"])


class TesteDoRastreio(unittest.TestCase):
    def resultado(self, passou, rastreado):
        return executor.Resultado("m.py", passou, "", 1.0, "", "/tmp/x/gravacao.json", "/tmp/x/rastro.txt", rastreado)

    def test_falha_so_com_o_strace_roda_de_novo_sem_ele_e_o_resultado_vale(self):
        with mock.patch.object(executor, "strace_disponivel", return_value=True), mock.patch.object(
            executor, "rodar_modulo", side_effect=[self.resultado(False, True), self.resultado(True, False)],
        ) as rodar:
            resultado = executor.rodar_com_rastro("/r", "m.py", 5, True)
        self.assertTrue(resultado.passou)
        self.assertFalse(resultado.rastreado)
        self.assertEqual([c.args[3] for c in rodar.call_args_list], [True, False])

    def test_falha_de_verdade_continua_falha(self):
        with mock.patch.object(executor, "strace_disponivel", return_value=True), mock.patch.object(
            executor, "rodar_modulo", side_effect=[self.resultado(False, True), self.resultado(False, False)],
        ):
            self.assertFalse(executor.rodar_com_rastro("/r", "m.py", 5, True).passou)

    def test_modulo_que_nao_inicia_subprocesso_e_nao_e_rastreado(self):
        pasta = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(pasta, ignore_errors=True))
        Path(pasta, "pkg").mkdir()
        Path(pasta, "pkg", "__init__.py").write_text("")
        Path(pasta, "pkg", "test_x.py").write_text(PASSA)
        resultado = executor.rodar_com_rastro(pasta, "pkg/test_x.py", 60, False)
        self.assertTrue(resultado.passou)
        self.assertFalse(resultado.rastreado)


class TesteDaContencao(unittest.TestCase):
    def test_com_systemd_o_comando_limita_a_memoria_e_baixa_a_prioridade(self):
        with mock.patch.object(executor, "systemd_disponivel", return_value=True):
            comando = executor.prefixo_de_contencao()
        self.assertEqual(comando[:4], ["systemd-run", "--user", "--scope", "-q"])
        self.assertIn("MemoryMax=2G", comando)
        self.assertEqual(comando[-3:], ["nice", "-n", "19"])

    def test_modulo_pode_declarar_o_proprio_teto_de_memoria(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "test_a.py").write_text('MEMORIA_MAXIMA = "6G"\n')
            Path(pasta, "test_b.py").write_text("x = 1\n")
            Path(pasta, "test_c.py").write_text('# MEMORIA_MAXIMA = "9G"\nOUTRA = "MEMORIA_MAXIMA = \\"9G\\""\n')
            self.assertEqual(executor.memoria_do_modulo(pasta, "test_a.py"), "6G")
            self.assertEqual(executor.memoria_do_modulo(pasta, "test_b.py"), executor.MEMORIA_MAXIMA)
            self.assertEqual(executor.memoria_do_modulo(pasta, "test_c.py"), executor.MEMORIA_MAXIMA)
            self.assertEqual(executor.memoria_do_modulo(pasta, "nao_existe.py"), executor.MEMORIA_MAXIMA)
        with mock.patch.object(executor, "systemd_disponivel", return_value=True):
            self.assertIn("MemoryMax=6G", executor.prefixo_de_contencao("6G"))

    def test_modulo_declara_que_ignora_a_rede_do_ferramental(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "test_a.py").write_text("REDE_DO_FERRAMENTAL_IGNORADA = True\n")
            Path(pasta, "test_b.py").write_text("# REDE_DO_FERRAMENTAL_IGNORADA = True\nREDE_DO_FERRAMENTAL_IGNORADA = False\n")
            self.assertTrue(executor.ignora_rede_do_ferramental(pasta, "test_a.py"))
            self.assertFalse(executor.ignora_rede_do_ferramental(pasta, "test_b.py"))
            self.assertFalse(executor.ignora_rede_do_ferramental(pasta, "nao_existe.py"))

    def test_sem_systemd_so_baixa_a_prioridade(self):
        with mock.patch.object(executor, "systemd_disponivel", return_value=False):
            self.assertEqual(executor.prefixo_de_contencao(), ["nice", "-n", "19"])

    def test_nome_do_modulo(self):
        self.assertEqual(executor.nome_do_modulo("scripts/video/test_x.py"), "scripts.video.test_x")


if __name__ == "__main__":
    unittest.main()
