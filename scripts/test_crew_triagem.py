import json
import os
import unittest

from scripts.test_crew import CrewCase


def check(nome, resultado, link=""):
    return dict(__typename="CheckRun", name=nome, status="COMPLETED", conclusion=resultado, detailsUrl=link)


def pr(numero, branch="pi/job", checks=()):
    return dict(number=numero, title="PR %d" % numero, headRefName=branch, headRefOid="a" * 40, isDraft=False, state="OPEN",
                updatedAt="2026-12-10T12:00:00Z", statusCheckRollup=list(checks))


class TriagemCase(CrewCase):
    def setUp(self):
        super().setUp()
        self.abertas = {}
        self.modulo = self.crew.module("time_triagem")
        self.modulo.listar = self.listar
        repos = os.environ["CREW_REPOS"]
        with open(repos, "w") as f:
            json.dump({"Test": dict(path=self.repo, remote="dono/test"), "Outro": dict(path=self.repo, remote="dono/outro")}, f)

    def listar(self, remote):
        if remote not in self.abertas:
            raise self.crew.Fail("gh", "sem acesso a %s" % remote)
        return self.abertas[remote]

    def worker(self, nome, **campos):
        os.makedirs(os.path.join(self.state, nome), exist_ok=True)
        self.crew.write_meta(self.worker_meta(nome, "w4:p1", campos))

    def da_pr(self, numero):
        return next(p for p in self.modulo.triagem()["prs"] if p["number"] == numero)


class TestTriagem(TriagemCase):
    def test_a_pr_traz_o_estado_do_vigia_e_os_checks_que_falharam(self):
        self.abertas = {"dono/test": [pr(7, checks=[check("Freios", "FAILURE", "https://x/run/1"), check("Registro da PR", "SUCCESS")])],
                        "dono/outro": []}
        linha = self.da_pr(7)
        self.assertEqual(linha["estado"], "espera conserto do CI")
        self.assertEqual(linha["falhos"], [dict(nome="Freios", link="https://x/run/1")])
        self.assertEqual(linha["repo"], "Test")

    def test_o_autor_e_o_worker_do_branch_e_o_revisor_o_de_review_que_cita_a_pr(self):
        self.worker("t-job", branch="pi/job")
        self.worker("t-rev-7", type="review", branch="pi/rev-7", done_when="registro publicado na PR #7 no head")
        self.worker("t-rev-8", type="review", branch="pi/rev-8", done_when="registro publicado na PR #8 no head")
        self.abertas = {"dono/test": [pr(7, checks=[check("Registro da PR", "FAILURE")])], "dono/outro": []}
        linha = self.da_pr(7)
        self.assertEqual((linha["estado"], linha["autor"], linha["autor_fechado"]), ("espera revisão", "t-job", False))
        self.assertEqual(linha["revisores"], ["t-rev-7"])

    def test_revisor_fechado_nao_conta_e_autor_fechado_aparece(self):
        self.worker("t-job", branch="pi/job", closed=True)
        self.worker("t-rev-7", type="review", branch="pi/rev-7", done_when="PR #7 revisada", closed=True)
        self.abertas = {"dono/test": [pr(7)], "dono/outro": []}
        linha = self.da_pr(7)
        self.assertEqual((linha["autor"], linha["autor_fechado"], linha["revisores"]), ("t-job", True, []))

    def test_revisor_de_outro_repo_com_o_mesmo_numero_nao_conta(self):
        self.worker("o-rev-7", repo="Outro", type="review", branch="pi/rev-7", done_when="registro na PR #7 no head")
        self.abertas = {"dono/test": [pr(7)], "dono/outro": [pr(7, branch="pi/outro")]}
        feito = {(p["repo"], p["number"]): p["revisores"] for p in self.modulo.triagem()["prs"]}
        self.assertEqual(feito, {("Test", 7): [], ("Outro", 7): ["o-rev-7"]})

    def test_pr_sem_worker_aparece_e_repo_sem_acesso_vira_erro(self):
        self.abertas = {"dono/test": [pr(9, branch="de-fora")]}
        feito = self.modulo.triagem()
        self.assertEqual([(p["number"], p["autor"]) for p in feito["prs"]], [(9, None)])
        self.assertFalse(feito["ok"])
        self.assertIn("dono/outro", feito["erros"]["Outro"])


if __name__ == "__main__":
    unittest.main()
