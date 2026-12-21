import json
import os
import unittest

from scripts.test_crew_vigia import VigiaCase, verde_sem_registro


class SemPrPelaBranch(VigiaCase):
    def test_relatorio_de_branch_com_pr_nao_acorda(self):
        self.add_worker(type="implement", request="Implemente o item.")
        self.branch_com_pr = True
        self.add_events([dict(kind="report_written", worker="t-job")])
        self.assertEqual(self.rodada(), [])

    def test_relatorio_de_branch_sem_pr_acorda(self):
        self.add_worker(type="implement", request="Implemente o item.")
        self.add_events([dict(kind="report_written", worker="t-job")])
        self.assertIn("relatório sem PR: t-job", self.rodada()[0])

    def test_workers_de_prova_e_prototipo_nao_acordam(self):
        for tipo in ("prova", "prototype"):
            self.add_worker(name="t-" + tipo, type=tipo, pane="w4:p" + tipo)
            self.add_events([dict(kind="report_written", worker="t-" + tipo)])
        self.assertEqual(self.rodada(), [])


class CodigoSemPr(VigiaCase):
    def setUp(self):
        super().setUp()
        self.orfas = self.crew.module("crew_orfas")
        self.commit = None
        self.orfas.commit_mais_antigo = lambda meta: self.commit

    def commit_ha(self, minutos):
        self.commit = self.clock.now - minutos * 60

    def avisos_de_codigo(self):
        return [a for a in self.avisos() if "código sem PR" in a]

    def test_commit_antigo_de_worker_parado_sem_pr_avisa_uma_vez(self):
        self.add_worker(state="idle")
        self.commit_ha(31)
        self.assertEqual(len(self.avisos_de_codigo()), 0)
        self.rodada(1)
        self.assertEqual(len(self.avisos_de_codigo()), 1)
        self.rodada(1)
        self.assertEqual(len(self.avisos_de_codigo()), 1)

    def test_commit_recente_nao_avisa(self):
        self.add_worker(state="idle")
        self.commit_ha(10)
        self.rodada(1)
        self.assertEqual(self.avisos_de_codigo(), [])

    def test_worker_trabalhando_nao_avisa(self):
        self.add_worker(state="working")
        self.commit_ha(90)
        self.rodada(1)
        self.assertEqual(self.avisos_de_codigo(), [])

    def test_review_prova_e_research_parados_nao_avisam(self):
        for tipo in ("review", "prova", "research"):
            self.add_worker(name="t-" + tipo, type=tipo, state="idle", pane="w4:p" + tipo)
        self.commit_ha(31)
        self.rodada(1)
        self.assertEqual(self.avisos_de_codigo(), [])

    def test_quem_ja_foi_avisado_do_relatorio_sem_pr_nao_recebe_o_de_codigo(self):
        self.add_worker(type="implement", state="idle")
        self.add_events([dict(kind="report_written", worker="t-job")])
        self.rodada(2)
        self.commit_ha(31)
        self.rodada(29)
        self.assertEqual(self.avisos_de_codigo(), [])

    def test_branch_com_pr_nao_avisa(self):
        self.add_worker(state="idle")
        self.commit_ha(90)
        self.branch_com_pr = True
        self.rodada(1)
        self.assertEqual(self.avisos_de_codigo(), [])


class PrOrfa(VigiaCase):
    def setUp(self):
        super().setUp()
        self.orfas = self.crew.module("crew_orfas")

    def fechado(self):
        meta = self.add_worker()
        meta["closed"] = "2026-01-01T00:00:00+00:00"
        with open(os.path.join(self.state, "t-job", "meta.json"), "w") as f:
            json.dump(meta, f)
        self.prs = [verde_sem_registro()]
        self.orfas.rodada()
        self.crew.module("crew_prs").refresh()

    def test_pr_aberta_de_worker_fechado_aparece_com_o_veredito(self):
        self.fechado()
        self.assertEqual([p["estado"] for p in self.orfas.orfas()], ["espera revisão"])
        self.assertIn("espera revisão", "\n".join(self.orfas.linhas()))

    def test_pr_de_worker_vivo_nao_e_orfa(self):
        self.add_worker()
        self.prs = [verde_sem_registro()]
        self.rodada(3)
        self.assertEqual(self.orfas.orfas(), [])

    def test_avisa_uma_vez_depois_de_duas_horas(self):
        self.fechado()
        self.orfas.rodada()
        self.assertNotIn("pr_orfa", [e["kind"] for e in self.events()])
        self.clock.now += 121 * 60
        self.orfas.rodada()
        self.orfas.rodada()
        self.assertEqual([e["kind"] for e in self.events()].count("pr_orfa"), 1)


if __name__ == "__main__":
    unittest.main()
