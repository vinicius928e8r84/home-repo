import json
import os
import subprocess
import types
import unittest
from unittest import mock

from scripts.test_crew import CrewCase

NOVO, VELHO = "a" * 40, "b" * 40


LINK = "https://github.com/dono/%s/pull/7"


def registro(head, quem="OWNER", veredito="CLEAN"):
    return dict(authorAssociation=quem, body="Veredito: %s\nHead: %s\nRevisor: outro" % (veredito, head))


class FecharExigeDestino(CrewCase):
    def setUp(self):
        super().setUp()
        self.destino = self.crew.module("crew_destino")
        self.meta = self.add_worker()
        self.contem = False
        self.estado, self.da_herdeira, self.repo = "OPEN", "OPEN", "repo"
        self.erro_do_gh = self.historico = ""
        self.ramo = self.meta["branch"]

    def rodar(self, comando, _caminho):
        if comando[0] == "gh" and self.erro_do_gh:
            return subprocess.CompletedProcess(comando, 1, "", self.erro_do_gh)
        vista = self.prs[0] if "comments" in comando[-1] else dict(state=self.da_herdeira, headRefOid="c" * 40)
        respostas = {"remote": "git@github.com:dono/repo.git", "log": self.historico, "list": json.dumps(self.prs), "view": json.dumps(vista)}
        codigo = 0 if comando[1] != "merge-base" or self.contem else 1
        return subprocess.CompletedProcess(comando, codigo, respostas.get(comando[1] if comando[0] == "git" else comando[2], ""), "")

    def fechar(self, registros=(), herdeira=None):
        self.prs = [dict(number=7, url=LINK % self.repo, state=self.estado, headRefName=self.ramo, headRefOid=NOVO, comments=[], reviews=list(registros))]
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

    def test_revisao_com_achado_aberto_nao_basta(self):
        self.recusado(registros=[registro(NOVO, veredito="ISSUES")])
        self.recusado(registros=[registro(NOVO), registro(NOVO, veredito="ISSUES")])
        self.assertTrue(self.fechar(registros=[registro(VELHO, veredito="ISSUES"), registro(NOVO)])["ok"])

    def test_pr_revisada_neste_commit_fecha(self):
        self.assertTrue(self.fechar(registros=[registro(NOVO)])["ok"])

    def test_herdeira_so_vale_se_contem_o_commit(self):
        self.assertIn("não contém", self.recusado(herdeira=9))
        self.contem = True
        self.recusado(herdeira=7)
        self.da_herdeira = "CLOSED"
        self.recusado(herdeira=9)
        self.da_herdeira = "MERGED"
        self.assertTrue(self.fechar(herdeira=9)["ok"])

    def test_pr_de_outra_branch_da_mesma_pasta_tambem_conta(self):
        os.makedirs(self.meta["worktree"], exist_ok=True)
        self.ramo = "pi/segunda"
        self.historico = "commit: x\ncheckout: moving from %s to pi/segunda\n" % self.meta["branch"]
        self.recusado()
        self.ramo = "pi/de-outro"
        self.assertTrue(self.fechar()["ok"])

    def conversa(self, comando, resposta):
        sessao = self.crew.module("crew_sessao")
        pasta = os.path.join(self.tmp, "pi", "sessions", sessao.pasta_da_sessao(self.meta["worktree"]))
        os.makedirs(pasta, exist_ok=True)
        chamada = dict(type="toolCall", id="c1", name="bash", arguments=dict(command=comando))
        linhas = [dict(type="session", timestamp="2999-01-01T00:00:00.000Z"), dict(type="message", message=dict(role="assistant", content=[chamada])),
                  dict(type="message", message=dict(role="toolResult", toolCallId="c1", content=[dict(type="text", text=resposta)]))]
        with open(os.path.join(pasta, "a.jsonl"), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(linha, separators=(",", ":")) + "\n" for linha in linhas))
        return mock.patch.object(self.crew.module("crew_retomada"), "pi_dir", return_value=os.path.join(self.tmp, "pi"))

    def test_pr_criada_em_outra_pasta_ou_outro_repositorio_tambem_conta(self):
        self.ramo = "pi/feita-em-outra-pasta"
        for self.repo in ("repo", "outro"):
            with self.subTest(repo=self.repo), self.conversa("cd /outra && gh pr create --draft", "pronto\n%s\nfim" % (LINK % self.repo)):
                self.estado = "OPEN"
                self.assertIn(LINK % self.repo, self.recusado())
        self.estado = "MERGED"
        with self.conversa("gh pr create", LINK % "repo"):
            self.assertTrue(self.fechar()["ok"])

    def test_pr_que_o_worker_so_leu_nao_conta(self):
        self.ramo = "pi/de-outro"
        with self.conversa("gh pr view 7", LINK % "repo"):
            self.assertTrue(self.fechar()["ok"])

    def test_comando_que_nao_roda_ou_estoura_o_tempo_nao_fecha(self):
        for erro in (subprocess.TimeoutExpired("gh", 60), OSError("sem gh")):
            with self.subTest(erro=erro), mock.patch.object(self.destino.subprocess, "run", side_effect=erro), self.assertRaises(self.crew.Fail) as falha:
                self.destino.rodar(["gh"], self.tmp)
            self.assertIn("não consegui conferir", falha.exception.error)

    def test_sem_resposta_do_github_nao_fecha(self):
        self.erro_do_gh = "sem rede"
        self.assertIn("sem rede", self.recusado())


if __name__ == "__main__":
    unittest.main()
