import tempfile
import types
import unittest

from scripts import crew as crew_cli

PR = dict(number=7, title="t", createdAt="2026-12-21T10:30:00Z", mergedAt="2026-12-21T11:30:00Z",
          commits=[dict(oid="a", committedDate="2026-12-21T10:10:00Z"), dict(oid="b", committedDate="2026-12-21T11:00:00Z")],
          reviews=[dict(submittedAt="2026-12-21T10:40:00Z", body="Veredito: ACHADOS\nHead: a"), dict(submittedAt="2026-12-21T11:10:00Z", body="Veredito: CLEAN"),
                   dict(submittedAt="2026-12-21T11:12:00Z", body="Veredito: CLEAN")])
CHECKS = {"a": [dict(name="Freios", conclusion="failure", completed_at="2026-12-21T10:20:00Z")],
          "b": [dict(name="Freios", conclusion="success", completed_at="2026-12-21T11:15:00Z"),
                dict(name="Registro", conclusion="failure", completed_at="2026-12-21T11:01:00Z"),
                dict(name="Registro", conclusion="success", completed_at="2026-12-21T11:05:00Z")]}


class CicloCase(unittest.TestCase):
    def setUp(self):
        self.ciclo = crew_cli.module("crew_ciclo")
        self.pasta = tempfile.TemporaryDirectory()
        self.antes = (crew_cli.STATE, self.ciclo.gh)
        crew_cli.STATE = self.pasta.name
        self.ciclo.gh = lambda *a: PR if a[0] == "pr" else dict(check_runs=CHECKS[a[1].split("/")[-2]])
        self.metricas = [dict(worker="w", repo="home-repo", tarefa="x", tipo="implement", aberto="2026-12-21T10:00:00+00:00", pr=7, entrada=10, saida=5),
                         dict(worker="r", repo="home-repo", tarefa="rev7", tipo="review", aberto="2026-12-21T10:35:00+00:00", pr=None, entrada=1, saida=1)]
        modulo = self.ciclo.crew.module
        self.addCleanup(lambda: setattr(self.ciclo.crew, "module", modulo))
        self.addCleanup(lambda: setattr(self.ciclo, "gh", self.antes[1]))
        self.ciclo.crew.module = lambda nome: modulo(nome) if nome == "crew_registro" else types.SimpleNamespace(gravadas=lambda: self.metricas, custo=lambda m: 0.5)
        self.addCleanup(self.pasta.cleanup)
        self.addCleanup(lambda: setattr(crew_cli, "STATE", self.antes[0]))

    def test_linha_da_pr(self):
        linha = self.ciclo.linha_da_pr(7)
        self.assertEqual(linha["min"], dict(impl=30, espera_rev=10, conserto=20, ci=15, espera_merge=15, total=90))
        self.assertEqual((linha["voltas_revisao"], linha["falhas_freios"], linha["tokens"], linha["pct_espera"]), (1, 1, 17, 27.8))
        self.assertEqual(linha["marcos"]["ci_verde"], "2026-12-21T11:15:00Z")

    def test_registra_uma_vez_e_resume(self):
        self.assertEqual(self.ciclo.registrar_prs([7]), [7])
        self.assertEqual(self.ciclo.registrar_prs([7]), [])
        self.assertIn("espera_rev", self.ciclo.resumo(self.ciclo.gravadas()))
        self.assertEqual(self.ciclo.percentil([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 90), 9)

    def test_aberto_numerico_nao_derruba_a_linha(self):
        self.metricas[0]["aberto"] = 123
        self.assertEqual(self.ciclo.linha_da_pr(7)["marcos"]["worker_abriu"], None)

    def test_metrica_de_outro_repo_nao_entra(self):
        self.metricas.append(dict(worker="o", repo="Nova-AI", tarefa="y", tipo="implement", aberto="2026-12-21T06:00:00+00:00", pr=7, entrada=100, saida=23))
        self.assertEqual(self.ciclo.linha_da_pr(7)["tokens"], 17)

    def test_rodada_pede_so_os_merges_recentes(self):
        pedidos = []
        self.ciclo.gh = lambda *a: pedidos.append(a) or []
        antes = getattr(self.ciclo.crew, "workers", None)
        self.addCleanup(lambda: setattr(self.ciclo.crew, "workers", antes))
        self.ciclo.crew.workers = lambda: []
        self.assertIsNone(self.ciclo.rodada())
        busca = pedidos[0][pedidos[0].index("--search") + 1]
        self.assertTrue(busca.startswith("merged:>="))


if __name__ == "__main__":
    unittest.main()
