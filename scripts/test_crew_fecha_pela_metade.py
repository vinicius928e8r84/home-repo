import contextlib
import io
import os
import types
import unittest

from scripts.test_crew import git
from scripts.test_crew_vigia import VigiaCase


class FechaPelaMetade(VigiaCase):
    def worker_mesclado_com_arquivo_solto(self):
        meta = self.add_worker()
        git(self.repo, "worktree", "add", "-q", "-b", meta["branch"], meta["worktree"], "origin/main")
        self.commit(meta["worktree"], "mine")
        git(meta["worktree"], "push", "-q", "origin", "HEAD:main")
        with open(os.path.join(meta["worktree"], "solto.txt"), "w", encoding="utf-8") as f:
            f.write("lixo")
        return meta

    def fechar_sem_force(self):
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(self.crew.Fail) as falha:
            self.crew.cmd_close(types.SimpleNamespace(name="t-job", force=False))
        return falha.exception

    def test_close_que_falha_tira_o_closing_e_nao_grava_closed(self):
        self.worker_mesclado_com_arquivo_solto()
        falha = self.fechar_sem_force()
        self.assertEqual(falha.step, "worktree")
        meta = self.crew.read_meta("t-job")
        self.assertNotIn("closing", meta)
        self.assertNotIn("closed", meta)

    def test_painel_fechado_pelo_close_que_falhou_vira_gone_na_volta_seguinte(self):
        self.worker_mesclado_com_arquivo_solto()
        self.fechar_sem_force()
        self.rodada()
        self.assertIn("gone", self.kinds())

    def test_volta_do_vigia_no_meio_do_close_nao_engole_o_gone(self):
        self.worker_mesclado_com_arquivo_solto()
        self.herdr.on_close = self.rodada
        self.fechar_sem_force()
        self.assertNotIn("gone", self.kinds())
        self.herdr.on_close = None
        self.rodada()
        self.assertIn("gone", self.kinds())


if __name__ == "__main__":
    unittest.main()
