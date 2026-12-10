import os
import shutil
import stat
import subprocess
import unittest

from scripts.crew_pasta import pasta_temporaria

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
SH = shutil.which("sh")
CEIFADOR = os.path.join(SCRIPTS, "ceifador-ssh.sh").replace("\\", "/")
SESSAO = "sshd: factory@notty"
PARADO = 30 * 60


@unittest.skipUnless(SH, "sh is not installed")
class CeifadorSsh(unittest.TestCase):
    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-teste-")
        self.proc = self.caminho("proc")
        self.mortos = self.caminho("mortos")
        self.matar = self.caminho("matar.sh")
        os.makedirs(self.proc)
        with open(self.matar, "w", encoding="utf-8", newline="\n") as f:
            f.write('#!/bin/sh\necho "$1" >> "%s"\n' % self.mortos)
        os.chmod(self.matar, os.stat(self.matar).st_mode | stat.S_IEXEC)
        self.agora = 1_000_000

    def caminho(self, *partes):
        return os.path.join(self.tmp, *partes).replace("\\", "/")

    def processo(self, pid, nome, **campos):
        pai, trocas, inicio = campos.get("pai", 1), campos.get("trocas", 10), campos.get("inicio", 500)
        pasta = os.path.join(self.proc, str(pid))
        os.makedirs(pasta, exist_ok=True)
        with open(os.path.join(pasta, "cmdline"), "wb") as f:
            f.write(nome.encode() + b"\0")
        with open(os.path.join(pasta, "stat"), "w", encoding="utf-8", newline="\n") as f:
            f.write("%d (%s) S %d %s %d\n" % (pid, nome, pai, " ".join(["0"] * 17), inicio))
        with open(os.path.join(pasta, "status"), "w", encoding="utf-8", newline="\n") as f:
            f.write("Name:\tsshd\nvoluntary_ctxt_switches:\t%d\nnonvoluntary_ctxt_switches:\t0\n" % trocas)

    def rodar(self, depois=0, **extra):
        env = dict(os.environ, CEIFADOR_USUARIO="factory", CEIFADOR_PROC=self.proc, CEIFADOR_ESTADO=self.caminho("estado"),
                   CEIFADOR_AGORA=str(self.agora + depois), CEIFADOR_MATAR=self.matar, **extra)
        feito = subprocess.run([SH, CEIFADOR], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(feito.returncode, 0, feito.stderr)
        if not os.path.exists(self.mortos):
            return []
        with open(self.mortos, encoding="utf-8") as f:
            return f.read().split()

    def test_session_with_no_child_and_no_activity_for_30_minutes_is_killed(self):
        self.processo(100, SESSAO)
        self.assertEqual(self.rodar(), [])
        self.assertEqual(self.rodar(PARADO - 1), [])
        self.assertEqual(self.rodar(PARADO), ["100"])

    def test_activity_restarts_the_count(self):
        self.processo(100, SESSAO, trocas=10)
        self.rodar()
        self.processo(100, SESSAO, trocas=11)
        self.assertEqual(self.rodar(PARADO - 1), [])
        self.assertEqual(self.rodar(PARADO + PARADO - 2), [])
        self.assertEqual(self.rodar(PARADO + PARADO - 1), ["100"])

    def test_session_with_a_child_is_never_touched(self):
        self.processo(100, SESSAO)
        self.processo(101, "bash -c sleep 9", pai=100)
        self.rodar()
        self.assertEqual(self.rodar(10 * PARADO), [])

    def test_only_this_users_notty_sessions_are_candidates(self):
        self.processo(100, "sshd: factory")
        self.processo(101, "sshd: outro@notty")
        self.processo(102, "sshd: factory [priv]")
        self.processo(103, "sleep 99")
        self.rodar()
        self.assertEqual(self.rodar(10 * PARADO), [])

    def test_a_reused_pid_does_not_inherit_the_old_idle_time(self):
        self.processo(100, SESSAO, inicio=500)
        self.rodar()
        self.processo(100, SESSAO, inicio=900)
        self.assertEqual(self.rodar(PARADO), [])

    def test_a_session_that_vanishes_is_forgotten(self):
        self.processo(100, SESSAO)
        self.rodar()
        shutil.rmtree(os.path.join(self.proc, "100"))
        self.rodar(PARADO - 1)
        self.processo(100, SESSAO)
        self.assertEqual(self.rodar(PARADO), [])


if __name__ == "__main__":
    unittest.main()
