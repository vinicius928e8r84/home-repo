import json
import os
import subprocess
import types
import unittest
from unittest import mock

from scripts.test_crew import CrewCase

NOVO, VELHO = "a" * 40, "b" * 40


def registro(head, quem="OWNER"):
    return dict(authorAssociation=quem, body="Veredito: CLEAN\nHead: %s\nRevisor: outro" % head)


class FecharExigeDestino(CrewCase):
    def setUp(self):
        super().setUp()
        self.destino = self.crew.module("crew_destino")
        self.meta = self.add_worker()
        self.contem = False
        self.erro_do_gh = self.historico = ""
        self.ramo = self.meta["branch"]

    def rodar(self, comando, _caminho):
        if comando[0] == "gh" and self.erro_do_gh:
            return subprocess.CompletedProcess(comando, 1, "", self.erro_do_gh)
        vista = self.prs[0] if "comments" in comando[-1] else dict(state="OPEN", headRefOid="c" * 40)
        respostas = {"remote": "git@github.com:dono/repo.git", "log": self.historico, "list": json.dumps(self.prs), "view": json.dumps(vista)}
        codigo = 0 if comando[1] != "merge-base" or self.contem else 1
        return subprocess.CompletedProcess(comando, codigo, respostas.get(comando[1] if comando[0] == "git" else comando[2], ""), "")

    def fechar(self, registros=(), herdeira=None):
        self.prs = [dict(number=7, headRefName=self.ramo, headRefOid=NOVO, comments=[], reviews=list(registros))]
        with mock.patch.object(self.destino, "rodar", self.rodar), mock.patch.object(self.crew, "take_down", return_value=[]):
            return self.crew.cmd_close(types.SimpleNamespace(name="t-job", force=True, herdeira=herdeira))

    def recusado(self, **campos):
        with self.assertRaises(self.crew.Fail) as falha:
            self.fechar(**campos)
        self.assertFalse(self.crew.read_meta("t-job").get("closed"))
        return falha.exception.error

    def test_force_nao_fecha_com_pr_sem_revisao_neste_commit(self):
        self.assertIn("PR #7", self.recusado())
        self.recusado(registros=[registro(VELHO)])
        self.recusado(registros=[registro(NOVO, quem="NONE")])

    def test_pr_revisada_neste_commit_fecha(self):
        self.assertTrue(self.fechar(registros=[registro(NOVO)])["ok"])

    def test_herdeira_so_vale_se_contem_o_commit(self):
        self.assertIn("não contém", self.recusado(herdeira=9))
        self.contem = True
        self.recusado(herdeira=7)
        self.assertTrue(self.fechar(herdeira=9)["ok"])

    def test_pr_de_outra_branch_da_mesma_pasta_tambem_conta(self):
        os.makedirs(self.meta["worktree"], exist_ok=True)
        self.ramo = "pi/segunda"
        self.historico = "commit: x\ncheckout: moving from %s to pi/segunda\n" % self.meta["branch"]
        self.recusado()
        self.ramo = "pi/de-outro"
        self.assertTrue(self.fechar()["ok"])

    def test_sem_resposta_do_github_nao_fecha(self):
        self.erro_do_gh = "sem rede"
        self.assertIn("sem rede", self.recusado())


if __name__ == "__main__":
    unittest.main()
