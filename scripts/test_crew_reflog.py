import os
import unittest
from unittest import mock

from scripts.test_crew import CrewCase, git


class ReflogComAcento(CrewCase):
    def test_commit_com_acento_entra_na_main_e_conta_como_mesclado_num_windows_em_cp1252(self):
        path = os.path.join(self.tmp, "wt-job")
        base = git(self.repo, "rev-parse", "origin/main")
        git(self.repo, "worktree", "add", "-q", "-b", "pi/job", path, base)
        self.commit(path, "Índice da ÁREA")
        git(path, "push", "-q", "origin", "HEAD:main")
        meta = self.add_worker(branch="pi/job", base_sha=base)
        with mock.patch("locale.getencoding", return_value="cp1252", create=True):
            self.assertTrue(self.crew.has_own_commit(meta))
            self.assertTrue(self.crew.snapshot(meta, True)["merged"])


if __name__ == "__main__":
    unittest.main()
