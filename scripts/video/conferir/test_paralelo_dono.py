import os
import sys
import tempfile
import time
import unittest

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import paralelo_exec, paralelo_plano
    from scripts.video.conferir.base import ErroDeConferencia
    from scripts.video.conferir.test_paralelo import TUDO, rodar

DORME = "import os,sys,time\nopen(sys.argv[1],'w').write(str(os.getpid()))\ntime.sleep(60)"
QUEBRA = "import os,sys,time\nwhile not os.path.exists(sys.argv[1]):\n    time.sleep(0.05)\nsys.exit(2)"


def vivo(pid):
    try:
        with open(f"/proc/{pid}/stat") as arquivo:
            return arquivo.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


@exige_numpy
class MemoriaDoDono(unittest.TestCase):
    def comando(self, nome):
        job = {j.nome: j for j in paralelo_plano.planejar(TUDO)}[nome]
        return paralelo_exec.comando_do_job(job, ["conferir"], "py", paralelo_exec.prefixo_do_scope(job, True))

    def test_mutante_memoria_maxima_trocada(self):
        for nome, limite in (("fundo", "2G"), ("telas", "2G"), ("sincronia", "2G"), ("leves", "2G"), ("ouvido", "5G")):
            prefixo, _ = self.comando(nome)
            self.assertEqual(["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={limite}", "-p", "OOMPolicy=continue"], prefixo[:8])

    def test_mutante_sem_oompolicy_continue_o_vigia_morre_com_o_filho(self):
        for nome in ("ouvido", "fundo", "telas", "sincronia", "leves"):
            prefixo, _ = self.comando(nome)
            self.assertIn("OOMPolicy=continue", prefixo)
            self.assertEqual("-p", prefixo[prefixo.index("OOMPolicy=continue") - 1])

    def test_so_a_transcricao_tem_4g(self):
        for j in paralelo_plano.planejar(TUDO):
            self.assertEqual("5G" if j.nome == "ouvido" else "2G", j.mem)

    def test_mutante_sem_nice(self):
        for nome in ("ouvido", "fundo", "telas"):
            prefixo, _ = self.comando(nome)
            self.assertEqual(["nice", "-n", "19"], prefixo[8:])

    def test_sem_systemd_o_nice_continua(self):
        job = paralelo_plano.planejar(TUDO)[0]
        prefixo, _ = paralelo_exec.comando_do_job(job, ["conferir"], "py", paralelo_exec.prefixo_do_scope(job, False))
        self.assertEqual(["nice", "-n", "19"], prefixo)

    def test_mutante_morte_por_memoria_engolida(self):
        for codigo in (137, -9, -15):
            with self.assertRaises(ErroDeConferencia) as erro:
                rodar(paralelo_plano.planejar(TUDO), 3, codigos={"fundo": codigo}, oom=("fundo",), duracao=3)
            self.assertIn("out of memory", str(erro.exception))
            self.assertIn("fundo", str(erro.exception))

    def test_codigo_de_morte_sem_prova_de_oom_nao_diz_falta_de_memoria(self):
        for codigo in (137, -9, -15):
            with self.assertRaises(ErroDeConferencia) as erro:
                rodar(paralelo_plano.planejar(TUDO), 3, codigos={"fundo": codigo}, duracao=3)
            self.assertNotIn("out of memory", str(erro.exception))
            self.assertIn(str(codigo), str(erro.exception))

    def test_outro_codigo_de_erro_nao_diz_falta_de_memoria(self):
        with self.assertRaises(ErroDeConferencia) as erro:
            rodar(paralelo_plano.planejar(TUDO), 3, codigos={"fundo": 2}, duracao=3)
        self.assertNotIn("out of memory", str(erro.exception))


def esperar_morrer(pid):
    limite = time.monotonic() + 5
    while vivo(pid) and time.monotonic() < limite:
        time.sleep(0.05)
    return not vivo(pid)


def ler_pid(arquivo):
    with open(arquivo, encoding="utf-8") as f:
        return int(f.read())


@exige_numpy
@unittest.skipUnless(os.path.isdir("/proc/self"), "precisa do /proc")
class SemOrfaos(unittest.TestCase):
    def correr(self, pasta, pid_arquivo):
        codigos = {"dorme": DORME, "quebra": QUEBRA}
        jobs = [paralelo_plano.Job("dorme", ("som",), "imagem"), paralelo_plano.Job("quebra", ("fundo",), "imagem")]

        def iniciar(job):
            return paralelo_exec.Processo(job, [], [sys.executable, "-c", codigos[job.nome], pid_arquivo], pasta)

        ambiente = paralelo_exec.Ambiente(lambda: paralelo_exec.Folga(20000, 1.0, 8), lambda _: time.sleep(0.05))
        inicio = time.monotonic()
        with self.assertRaises(ErroDeConferencia):
            paralelo_exec.executar(jobs, 2, iniciar, ambiente)
        return time.monotonic() - inicio

    def test_grupo_que_quebra_nao_deixa_filho_vivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            pid_arquivo = os.path.join(pasta, "dorme.pid")
            try:
                self.assertLess(self.correr(pasta, pid_arquivo), 20)
                self.assertTrue(esperar_morrer(ler_pid(pid_arquivo)))
            finally:
                if os.path.exists(pid_arquivo) and vivo(ler_pid(pid_arquivo)):
                    os.kill(ler_pid(pid_arquivo), 9)


if __name__ == "__main__":
    unittest.main()
