import sys
import unittest
from unittest import mock

from scripts import firstmate


class SshSemWsl(unittest.TestCase):
    def test_o_ssh_nunca_passa_pelo_wsl(self):
        with mock.patch.object(sys, "platform", "win32"):
            self.assertNotIn("wsl.exe", firstmate.ssh_cmd())

    def test_no_windows_o_destino_e_o_apelido_vps_do_ssh_do_windows(self):
        feito = mock.Mock(returncode=0, stdout=b"", stderr=b"")
        with mock.patch.object(firstmate, "HOST", "vps"), mock.patch.object(firstmate.subprocess, "run", return_value=feito) as run:
            firstmate.call("true")
        self.assertIn("vps", run.call_args[0][0])
        self.assertNotIn("wsl.exe", run.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
