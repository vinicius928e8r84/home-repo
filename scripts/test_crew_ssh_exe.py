import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crew_remote


class SshExecutable(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.git = os.path.join(self.tmp, "Git", "cmd", "git.exe")
        self.ssh = os.path.join(self.tmp, "Git", "usr", "bin", "ssh.exe")
        for path in (self.git, self.ssh):
            os.makedirs(os.path.dirname(path))
            open(path, "w").close()

    def test_windows_uses_the_ssh_that_ships_with_git_because_the_openssh_of_windows_leaves_sessions_open_on_the_host(self):
        with mock.patch.object(crew_remote.os, "name", "nt"), mock.patch.object(crew_remote.shutil, "which", return_value=self.git):
            self.assertEqual(crew_remote.ssh_exe(), self.ssh)
            self.assertEqual(crew_remote.ssh_argv("vps")[0], self.ssh)

    def test_falls_back_to_the_ssh_on_the_path(self):
        with mock.patch.object(crew_remote.os, "name", "nt"), mock.patch.object(crew_remote.shutil, "which", return_value=None):
            self.assertEqual(crew_remote.ssh_exe(), "ssh")
        os.remove(self.ssh)
        with mock.patch.object(crew_remote.os, "name", "nt"), mock.patch.object(crew_remote.shutil, "which", return_value=self.git):
            self.assertEqual(crew_remote.ssh_exe(), "ssh")
        with mock.patch.object(crew_remote.os, "name", "posix"):
            self.assertEqual(crew_remote.ssh_exe(), "ssh")

    def test_crew_ssh_still_wins(self):
        with mock.patch.dict(os.environ, CREW_SSH="meu-ssh"), mock.patch.object(crew_remote, "ssh_exe", return_value="outro"):
            self.assertEqual(crew_remote.ssh_argv("vps")[0], "meu-ssh")


if __name__ == "__main__":
    unittest.main()
