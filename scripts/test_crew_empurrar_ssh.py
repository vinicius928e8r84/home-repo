import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crew

RECEPTOR = "import json, sys\nprint(json.dumps(dict(ok=True, cursor=len(sys.stdin.buffer.read()))))"
MUDO = "import sys, time\ntime.sleep(30)"


def programa(codigo):
    return [sys.executable, "-c", codigo]


class EnvioParaVps(unittest.TestCase):
    def setUp(self):
        self.empurrar = crew.module("crew_empurrar")
        self.pacote = dict(maquina="pc", enche="ç" * 200000)
        self.bytes = len(json.dumps(self.pacote, ensure_ascii=False).encode("utf-8"))
        patch = mock.patch.dict(os.environ, CREW_CHIEF_EM="vps")
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("CREW_SSH", None)

    def com(self, *programas):
        return mock.patch.object(self.empurrar, "programas", return_value=list(programas))

    def test_windows_tries_the_ssh_of_git_first_and_then_the_one_on_the_path(self):
        remoto = crew.module("crew_remote")
        with mock.patch.object(remoto, "ssh_exe", return_value="ssh-do-git"):
            primeiro, segundo = self.empurrar.programas("vps")
        self.assertEqual((primeiro[0], segundo[0]), ("ssh-do-git", "ssh"))
        self.assertEqual(primeiro[1:], segundo[1:])
        self.assertEqual(primeiro[-1], "vps")

    def test_one_program_when_there_is_no_other_or_the_owner_named_one(self):
        remoto = crew.module("crew_remote")
        with mock.patch.object(remoto, "ssh_exe", return_value="ssh"):
            self.assertEqual(len(self.empurrar.programas("vps")), 1)
        with mock.patch.dict(os.environ, CREW_SSH="meu-ssh"):
            self.assertEqual([p[0] for p in self.empurrar.programas("vps")], ["meu-ssh"])

    def test_the_whole_packet_arrives_on_the_standard_input(self):
        with self.com(programa(RECEPTOR)):
            self.assertEqual(self.empurrar.enviar(self.pacote), dict(ok=True, cursor=self.bytes))

    def test_a_silent_program_is_cut_at_the_deadline_and_the_next_one_delivers(self):
        with self.com(programa(MUDO), programa(RECEPTOR)), mock.patch.object(self.empurrar, "ESPERA", 2):
            self.assertEqual(self.empurrar.enviar(self.pacote)["cursor"], self.bytes)

    def test_when_none_delivers_the_error_names_each_one_and_why(self):
        falho = programa("import sys\nsys.exit('sem chave')")
        with self.com(programa(MUDO), falho), mock.patch.object(self.empurrar, "ESPERA", 2):
            with self.assertRaises(ValueError) as erro:
                self.empurrar.enviar(self.pacote)
        texto = str(erro.exception)
        self.assertIn("nenhum ssh entregou o pacote a vps", texto)
        self.assertIn("sem resposta em 2 s", texto)
        self.assertIn("saiu com 1: sem chave", texto)


if __name__ == "__main__":
    unittest.main()
