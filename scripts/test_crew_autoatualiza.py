import json
import os
import subprocess
import unittest

from scripts.test_crew import CrewCase, git


class AutoatualizaCase(CrewCase):
    def setUp(self):
        super().setUp()
        self.mod = self.crew.module("crew_autoatualiza")
        self.chamadas = []
        self.mod.gh = self.gh
        self.mod.crew.load = lambda nome: dict(uniao=["notas.md"], pular=["Test#9"]) if nome == "autoatualiza.json" else self.crew.load(nome)
        self.dirty_json = None

    def gh(self, cwd, *args):
        self.chamadas.append(args)
        if args[:2] == ("pr", "list"):
            return 0, self.dirty_json
        return 0, ""

    def prs(self, *numeros, head="h1", fork=False):
        self.dirty_json = json.dumps([dict(number=n, headRefName="pi/job%d" % n, headRefOid=head, isCrossRepository=fork,
                                           mergeStateStatus="DIRTY") for n in numeros])

    def avisos_de_conflito(self):
        return [e for e in self.crew.read_events() if e["kind"] == "pr_conflito"]

    def escrever(self, onde, nome, texto, msg):
        with open(os.path.join(onde, nome), "w") as f:
            f.write(texto)
        git(onde, "add", ".")
        git(onde, "commit", "-q", "-m", msg)

    def ramo(self, n, nome, texto):
        git(self.repo, "checkout", "-q", "-b", "pi/job%d" % n, "main")
        self.escrever(self.repo, nome, texto, "ramo")
        git(self.repo, "push", "-q", "origin", "pi/job%d" % n)
        git(self.repo, "checkout", "-q", "main")

    def principal(self, nome, texto):
        self.escrever(self.repo, nome, texto, "main")
        git(self.repo, "push", "-q", "origin", "main")

    def origem(self, *args):
        return subprocess.run(["git", "--git-dir", os.path.join(self.tmp, "origin.git")] + list(args), capture_output=True, text=True).stdout.strip()

    def rodar(self, agora=1000):
        return self.mod.rodada(agora=agora)

    def etiquetas(self):
        return [c for c in self.chamadas if c[:2] == ("pr", "edit")]


class Atualiza(AutoatualizaCase):
    def test_merge_limpo_vai_por_push_normal_com_dois_pais(self):
        self.ramo(1, "a.txt", "a")
        self.principal("b.txt", "b")
        self.prs(1)
        self.assertEqual(self.rodar()["feito"], [("Test#1", "atualizada", [])])
        pais = self.origem("log", "-1", "--format=%P", "pi/job1").split()
        self.assertEqual(len(pais), 2)
        self.assertEqual(self.origem("rev-parse", "main"), pais[1])
        self.assertEqual(self.etiquetas(), [])
        self.assertEqual(git(self.repo, "worktree", "list").count("\n"), 0)

    def test_arquivo_de_uniao_junta_os_dois_lados(self):
        self.principal("notas.md", "a\n")
        self.ramo(2, "notas.md", "a\nramo\n")
        self.principal("notas.md", "a\nmain\n")
        self.prs(2)
        self.assertEqual(self.rodar()["feito"][0][1], "atualizada")
        texto = self.origem("show", "pi/job2:notas.md")
        self.assertIn("ramo", texto)
        self.assertIn("main", texto)

    def test_conflito_sem_regra_etiqueta_e_emite_um_evento(self):
        self.principal("x.txt", "base\n")
        self.ramo(3, "x.txt", "ramo\n")
        self.principal("x.txt", "main\n")
        antes = self.origem("rev-parse", "pi/job3")
        self.prs(3)
        self.assertEqual(self.rodar()["feito"], [("Test#3", "conflito", ["x.txt"])])
        self.assertEqual(self.origem("rev-parse", "pi/job3"), antes)
        self.assertEqual(len(self.etiquetas()), 1)
        eventos = self.avisos_de_conflito()
        self.assertEqual(len(eventos), 1)
        self.assertEqual(eventos[0]["prs"], [dict(repo="Test", pr=3, arquivos=["x.txt"])])

    def conflito(self, n):
        self.principal("x%d.txt" % n, "base\n")
        self.ramo(n, "x%d.txt" % n, "ramo\n")
        self.principal("x%d.txt" % n, "main\n")

    def test_main_nova_tenta_de_novo_mas_nao_avisa_de_novo_com_o_mesmo_head(self):
        self.conflito(3)
        self.prs(3)
        self.rodar(1000)
        self.principal("y.txt", "novo")
        self.assertEqual(len(self.rodar(2000)["feito"]), 1)
        self.assertEqual(len(self.avisos_de_conflito()), 1)
        self.assertEqual(len(self.etiquetas()), 1)

    def test_head_novo_da_pr_avisa_de_novo(self):
        self.conflito(3)
        self.prs(3)
        self.rodar(1000)
        self.principal("y.txt", "novo")
        self.prs(3, head="h2")
        self.rodar(2000)
        self.assertEqual(len(self.avisos_de_conflito()), 2)

    def test_varias_prs_viram_um_aviso_so(self):
        self.conflito(3)
        self.conflito(4)
        self.prs(3, 4)
        self.rodar()
        eventos = self.avisos_de_conflito()
        self.assertEqual(len(eventos), 1)
        self.assertEqual([p["pr"] for p in eventos[0]["prs"]], [3, 4])
        self.assertEqual(len(self.etiquetas()), 2)

    def test_pr_de_fork_e_ignorada(self):
        self.conflito(3)
        self.prs(3, fork=True)
        self.assertEqual(self.rodar()["feito"], [])
        self.assertEqual(self.avisos_de_conflito(), [])
        self.assertEqual(self.chamadas[-1][:2], ("pr", "list"))

    def test_pr_da_lista_pular_nao_e_tocada(self):
        self.conflito(9)
        antes = self.origem("rev-parse", "pi/job9")
        self.prs(9)
        self.assertEqual(self.rodar()["feito"], [])
        self.assertEqual(self.origem("rev-parse", "pi/job9"), antes)
        self.assertEqual(self.etiquetas(), [])
        self.assertEqual(self.avisos_de_conflito(), [])

    def test_mesma_main_nao_tenta_de_novo_e_main_nova_tenta(self):
        self.principal("x.txt", "base\n")
        self.ramo(3, "x.txt", "ramo\n")
        self.principal("x.txt", "main\n")
        self.prs(3)
        self.rodar(1000)
        self.assertEqual(self.rodar(2000)["feito"], [])
        self.principal("y.txt", "novo")
        self.assertEqual(len(self.rodar(3000)["feito"]), 1)

    def test_dentro_do_intervalo_nao_faz_nada(self):
        self.prs()
        self.rodar(1000)
        self.assertIsNone(self.rodar(1010))
        self.assertIsNone(self.rodar(1059))

    def test_passado_um_minuto_olha_de_novo(self):
        self.prs()
        self.rodar(1000)
        self.assertIsNotNone(self.rodar(1060))

    def test_sem_pr_em_conflito_nao_toca_em_nada(self):
        self.prs()
        self.assertEqual(self.rodar()["feito"], [])

    def test_nunca_usa_force_nem_rebase_nem_pular_gancho(self):
        import inspect
        fonte = inspect.getsource(self.mod)
        for proibido in ("force", "rebase", "push -f", "\"-f\"", "no-verify", "--delete"):
            self.assertNotIn(proibido, fonte)

    def test_dry_run_nao_empurra_nem_etiqueta(self):
        self.ramo(1, "a.txt", "a")
        self.principal("b.txt", "b")
        antes = self.origem("rev-parse", "pi/job1")
        self.prs(1)
        self.assertEqual(self.mod.rodada(enviar=False)["feito"], [("Test#1", "limpo", [])])
        self.assertEqual(self.origem("rev-parse", "pi/job1"), antes)
        self.assertEqual(self.etiquetas(), [])


class AcordaOChief(AutoatualizaCase):
    def test_vigia_avisa_o_conflito_com_arquivos(self):
        self.crew.emit("pr_conflito", "autoatualiza", prs=[dict(repo="Test", pr=3, arquivos=["x.txt", "y.txt"]),
                                                          dict(repo="Test", pr=4, arquivos=["z.txt"])])
        vigia = self.crew.module("crew_vigia")
        self.assertIn("2 PRs em conflito precisam de LLM: Test#3 (x.txt, y.txt); Test#4 (z.txt)", vigia.texto(self.crew.read_events()[-1]))


if __name__ == "__main__":
    unittest.main()
