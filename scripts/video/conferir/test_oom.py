import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import paralelo, paralelo_exec, paralelo_plano
    from scripts.video.conferir.base import ErroDeConferencia
    from scripts.video.conferir.principal import Opcoes

COMER = "import os,sys,time\nopen(os.environ['CONFERIR_EM_CURSO'],'w').write('x.checagem')\na=[]\nwhile True:\n    a.append(bytearray(8<<20)); time.sleep(0.01)\n"
SAIR = "import sys\nsys.exit(9)\n"
SE_MATAR = "import os,signal\nos.kill(os.getpid(), signal.SIGKILL)\n"


def tem_scope():
    if not shutil.which("systemd-run"):
        return False
    try:
        return subprocess.run(["systemd-run", "--user", "--scope", "-q", "true"], capture_output=True, timeout=20, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


TEM_SCOPE = tem_scope()


def resposta(texto):
    return lambda *_a, **_k: SimpleNamespace(stdout=texto.encode("utf-8"))


@exige_numpy
class Provas(unittest.TestCase):
    def test_o_contador_oom_kill_do_cgroup_e_lido(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertEqual(paralelo_exec.mortes_por_memoria(pasta), 0)
            (Path(pasta) / "memory.events").write_text("low 0\nhigh 0\nmax 4\noom 2\noom_kill 2\n", encoding="utf-8")
            self.assertEqual(paralelo_exec.mortes_por_memoria(pasta), 2)
            (Path(pasta) / "memory.events").write_text("oom 0\noom_kill 0\n", encoding="utf-8")
            self.assertEqual(paralelo_exec.mortes_por_memoria(pasta), 0)

    def test_o_systemd_diz_oom_pelo_resultado_ou_pelo_journal(self):
        self.assertTrue(paralelo_exec.systemd_diz_oom("u", resposta("oom-kill\n")))
        self.assertTrue(paralelo_exec.systemd_diz_oom("u", resposta("u.scope: A process of this unit has been killed by the OOM killer.")))
        self.assertFalse(paralelo_exec.systemd_diz_oom("u", resposta("success\n")))
        self.assertFalse(paralelo_exec.systemd_diz_oom(None, resposta("oom-kill")))

        def so_o_journal(comando, **_):
            return SimpleNamespace(stdout=b"Failed with result 'oom-kill'." if comando[0] == "journalctl" else b"")

        self.assertTrue(paralelo_exec.systemd_diz_oom("u", so_o_journal))

        def sem_ferramenta(*_a, **_k):
            raise FileNotFoundError("systemctl")

        self.assertFalse(paralelo_exec.systemd_diz_oom("u", sem_ferramenta))

    def test_o_scope_leva_o_nome_que_o_pai_consulta_depois(self):
        job = paralelo_plano.Job("tudo", (), "", "2G")
        prefixo, _ = paralelo_exec.comando_do_job(job, [], "py", paralelo_exec.prefixo_do_scope(job, True, "conferir-tudo-1"))
        self.assertIn("--unit=conferir-tudo-1", prefixo)
        self.assertEqual(prefixo[prefixo.index("-p") + 1], "MemoryMax=2G")
        self.assertNotIn("--unit=", " ".join(paralelo_exec.prefixo_do_scope(job, True)))

    def test_o_limite_do_job_unico_cabe_dentro_do_do_pai(self):
        self.assertEqual(paralelo_exec.limite_sob_o_pai("4G", None), "4G")
        self.assertEqual(paralelo_exec.limite_sob_o_pai("4G", 2000), f"{2000 - paralelo_exec.MARGEM_DO_PAI_MB}M")
        self.assertEqual(paralelo_exec.limite_sob_o_pai("2G", 99999), "2048M")
        self.assertEqual(paralelo_exec.limite_sob_o_pai("2G", 10), f"{paralelo_exec.PISO_MB}M")

    def test_o_processo_guarda_a_contagem_vista_com_ele_vivo(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(paralelo_exec, "cgroup_do", lambda pid: Path(pasta) / ("eu" if pid == os.getpid() else "filho")), mock.patch.object(paralelo_exec, "systemd_diz_oom", return_value=False):
            job = paralelo_plano.Job("tudo", (), "", "2G")
            h = paralelo_exec.Processo(job, ["nice", "-n", "19"], [sys.executable, "-c", "pass"], pasta)
            h.p.wait()
            self.assertFalse(h.faltou_memoria())
            with mock.patch.object(paralelo_exec, "mortes_por_memoria", return_value=1):
                h.uso_mb()
            self.assertTrue(h.faltou_memoria())
            h.arquivo_de_erros.close()


@exige_numpy
@unittest.skipUnless(TEM_SCOPE, "precisa de systemd-run --user")
class FaltaDeMemoriaDeVerdade(unittest.TestCase):
    def iniciar(self, codigo, limite="100M"):
        def criar(job, prefixo, app, pasta):
            prefixo, _ = paralelo_exec.comando_do_job(job, [], sys.executable, paralelo_exec.prefixo_do_scope(job, True, f"conferir-teste-{os.getpid()}-{time.monotonic_ns()}", limite))
            return paralelo_exec.Processo(job, prefixo, [sys.executable, "-c", codigo], pasta)

        return criar

    def rodar(self, codigo, limite_do_job=1):
        args = SimpleNamespace(video="v.mp4", parte=None, raiz=".", comando_montar=None, prosodia=None, soltas=None, aprovado=None, legendas=None, ouvido=None, trechos=None, threads=2, pedacos=None, tempos=None)
        with mock.patch.object(paralelo_exec, "limite_sob_o_pai", return_value="100M"):
            return paralelo.conferir("v.mp4", Opcoes(cache=""), args, paralelo.Sessao(("som", "fala"), limite_do_job, None, self.iniciar(codigo)))

    def test_paralelo_1_com_oom_de_verdade_diz_sem_memoria_em_qual_checagem(self):
        with self.assertRaises(ErroDeConferencia) as erro:
            self.rodar(COMER)
        texto = str(erro.exception)
        self.assertIn("sem memória (out of memory) em x.checagem", texto)
        self.assertIn("todos", texto)
        self.assertIn("100M", texto)

    def test_o_codigo_que_o_systemd_devolve_depois_do_oom_nao_importa(self):
        with tempfile.TemporaryDirectory() as pasta:
            job = paralelo_plano.Job("tudo", (), "", "100M")
            h = self.iniciar(COMER)(job, [], [], pasta)
            while h.poll() is None:
                time.sleep(0.1)
            self.assertIn(h.p.returncode, (137, -9, -15))
            self.assertTrue(h.faltou_memoria())
            self.assertIn("(out of memory) em x.checagem", paralelo_exec.motivo(h.p.returncode, h, job))

    def test_sair_com_erro_ou_ser_morto_sem_oom_nao_vira_falta_de_memoria(self):
        for codigo in (SAIR, SE_MATAR):
            with self.assertRaises(ErroDeConferencia) as erro:
                self.rodar(codigo)
            self.assertNotIn("out of memory", str(erro.exception))
        self.assertRegex(str(erro.exception), "morreu com código (137|-9)")


if __name__ == "__main__":
    unittest.main()
