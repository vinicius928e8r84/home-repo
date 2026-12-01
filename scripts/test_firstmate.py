import importlib
import sys
import unittest
from unittest import mock

from scripts import firstmate


def carregar_em(plataforma):
    with mock.patch.object(sys, "platform", plataforma):
        return importlib.reload(firstmate)


class SshSemWsl(unittest.TestCase):
    def tearDown(self):
        importlib.reload(firstmate)

    def test_o_ssh_nunca_passa_pelo_wsl(self):
        with mock.patch.object(sys, "platform", "win32"), mock.patch.object(firstmate.shutil, "which", return_value=None):
            self.assertEqual(firstmate.ssh_cmd(), ["ssh"])

    def test_no_windows_o_destino_e_o_apelido_vps_do_ssh_do_windows(self):
        self.assertEqual(carregar_em("win32").HOST, "vps")

    def test_no_linux_o_destino_segue_o_mesmo(self):
        self.assertEqual(carregar_em("linux").HOST, "main-vps-factory")


if __name__ == "__main__":
    unittest.main()
