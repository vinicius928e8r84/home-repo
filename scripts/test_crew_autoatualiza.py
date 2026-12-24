import json
import os
import subprocess
import sys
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
        self.textos = dict(comments=[], reviews=[])
        self.leitura = 0
        self.dono("Dono", "dono@exemplo.com")

    def dono(self, nome, email):
        git(self.repo, "config", "user.name", nome)
        git(self.repo, "config", "user.email", email)

    def gh(self, cwd, *args):
        self.chamadas.append(args)
        if args[:2] == ("pr", "list"):
            return 0, self.dirty_json
        if args[:2] == ("pr", "view"):
            return self.leitura, json.dumps(self.textos)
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


class RespeitaORepositorio(AutoatualizaCase):
    def atrasada(self, n=1):
        self.ramo(n, "a%d.txt" % n, "a")
        self.principal("b%d.txt" % n, "b")
        self.prs(n)
        return self.origem("rev-parse", "pi/job%d" % n)

    def gancho(self, texto):
        pasta = os.path.join(self.tmp, "ganchos")
        os.makedirs(pasta)
        caminho = os.path.join(pasta, "pre-push")
        with open(caminho, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
        os.chmod(caminho, 0o755)
        git(self.repo, "config", "core.hooksPath", pasta.replace("\\", "/"))

    def nada_sobrou(self):
        self.assertEqual(git(self.repo, "worktree", "list").count("\n"), 0)
        self.assertEqual(git(self.repo, "branch", "--list", "autoatualiza/*"), "")

    def avisada(self):
        return self.avisos_de_conflito()[-1]["prs"][0]["arquivos"][0]

    def com_clean(self, head, onde="comments"):
        self.textos[onde] = [dict(body="Registro de revisão independente\n\n**Veredito:** CLEAN\nHead: `%s`\n" % head)]

    def test_o_merge_leva_a_autoria_configurada_no_clone(self):
        self.atrasada()
        self.assertEqual(self.rodar()["feito"], [("Test#1", "atualizada", [])])
        self.assertEqual(self.origem("log", "-1", "--format=%an %ae %cn %ce", "pi/job1"), "Dono dono@exemplo.com Dono dono@exemplo.com")
        self.nada_sobrou()

    def test_sem_identidade_nao_empurra_e_avisa(self):
        for n, falta in ((1, "user.name"), (2, "user.email")):
            with self.subTest(falta):
                self.dono("Dono", "dono@exemplo.com")
                git(self.repo, "config", "--unset", falta)
                antes = self.atrasada(n)
                self.assertEqual(self.rodar(n * 1000)["feito"][0][1], "sem_identidade")
                self.assertEqual(self.origem("rev-parse", "pi/job%d" % n), antes)
                self.assertIn("user.email", self.avisada())

    def test_o_gancho_do_repositorio_recebe_o_ramo_e_barra_o_push(self):
        antes = self.atrasada()
        self.gancho("#!/bin/sh\nwhile read -r ref resto; do case \"$ref\" in refs/heads/*) echo autoria recusada >&2; exit 1;; esac; done\nexit 0\n")
        self.assertEqual(self.rodar()["feito"][0][1], "conflito")
        self.assertEqual(self.origem("rev-parse", "pi/job1"), antes)
        self.assertIn("push recusado", self.avisada())
        self.nada_sobrou()

    def test_ramo_de_worker_aberto_nao_recebe_push_e_o_worker_e_avisado_uma_vez(self):
        antes = self.atrasada()
        self.add_worker(name="t-dono", branch="pi/job1")
        self.assertEqual(self.rodar()["feito"], [("Test#1", "com_worker", ["t-dono"])])
        self.principal("c.txt", "c")
        self.rodar(2000)
        self.assertEqual(self.origem("rev-parse", "pi/job1"), antes)
        ditos = [e for e in self.crew.read_events() if e["kind"] == "told"]
        self.assertEqual([e["worker"] for e in ditos], ["t-dono"])
        self.assertIn("Test#1", ditos[0]["message"])
        self.assertEqual(self.avisos_de_conflito(), [])
        self.assertEqual(self.etiquetas(), [])

    def test_ramo_aberto_na_pasta_do_worker_tambem_e_dele(self):
        antes = self.atrasada()
        pasta = os.path.join(self.home, "worktrees", "outra")
        git(self.repo, "worktree", "add", "-q", pasta, "pi/job1")
        self.add_worker(name="t-dono", branch="pi/primeira", worktree=pasta.replace("\\", "/"))
        self.assertEqual(self.rodar()["feito"], [("Test#1", "com_worker", ["t-dono"])])
        self.assertEqual(self.origem("rev-parse", "pi/job1"), antes)

    def test_worker_que_nao_recebe_o_aviso_leva_a_pr_ao_chief(self):
        self.atrasada()
        self.add_worker(name="t-dono", branch="pi/job1")

        def falha(_pedido):
            raise self.crew.Fail("prompt", "painel mudo")

        self.crew.cmd_tell = falha
        self.rodar()
        self.assertIn("t-dono", self.avisada())

    def test_worker_fechado_ou_de_outro_ramo_nao_segura_a_pr(self):
        self.atrasada()
        self.add_worker(name="t-velho", branch="pi/job1", closed="2026-12-24T10:00:00+00:00")
        self.add_worker(name="t-outro", pane="w4:p2", branch="pi/outro")
        self.add_worker(name="t-outro-repo", pane="w4:p3", branch="pi/job1", repo="Outro")
        self.assertEqual(self.rodar()["feito"], [("Test#1", "atualizada", [])])

    def test_head_com_clean_registrado_so_avisa_o_chief(self):
        for n, onde in ((1, "comments"), (2, "reviews")):
            with self.subTest(onde):
                antes = self.atrasada(n)
                self.prs(n, head=antes)
                self.textos = dict(comments=[], reviews=[])
                self.com_clean(antes, onde)
                self.assertEqual(self.rodar(n * 1000)["feito"][0][1], "revisada")
                self.assertEqual(self.origem("rev-parse", "pi/job%d" % n), antes)
                self.assertIn("CLEAN", self.avisada())
        self.assertEqual(self.etiquetas(), [])

    def test_clean_de_head_velho_ou_achados_no_head_nao_seguram(self):
        antes = self.atrasada()
        self.prs(1, head=antes)
        self.textos["comments"] = [dict(body="Veredito: CLEAN\nHead: %s" % ("a" * 40)), dict(body="Veredito: ACHADOS\nHead: %s" % antes)]
        self.assertEqual(self.rodar()["feito"], [("Test#1", "atualizada", [])])

    def test_clean_com_worker_aberto_vai_ao_chief_e_nao_ao_worker(self):
        antes = self.atrasada()
        self.prs(1, head=antes)
        self.add_worker(name="t-dono", branch="pi/job1")
        self.com_clean(antes)
        self.assertEqual(self.rodar()["feito"][0][1], "revisada")
        self.assertEqual(len(self.avisos_de_conflito()), 1)

    def test_dica_do_gh_no_stderr_nao_estraga_a_leitura_e_o_erro_aparece(self):
        fala = "import sys; print('{}'); print('dica', file=sys.stderr); sys.exit(%d)"
        self.assertEqual(self.mod.executar([sys.executable, "-c", fala % 0], self.tmp), (0, "{}"))
        self.assertIn("dica", self.mod.executar([sys.executable, "-c", fala % 1], self.tmp)[1])

    def test_sem_conseguir_ler_a_revisao_nao_empurra_e_tenta_na_rodada_seguinte(self):
        antes = self.atrasada()
        self.leitura = 1
        self.assertIn("Test#1", self.rodar(1000)["erros"][0])
        self.assertEqual(self.origem("rev-parse", "pi/job1"), antes)
        self.leitura = 0
        self.assertEqual(self.rodar(2000)["feito"], [("Test#1", "atualizada", [])])


class AcordaOChief(AutoatualizaCase):
    def test_vigia_avisa_o_conflito_com_arquivos(self):
        self.crew.emit("pr_conflito", "autoatualiza", prs=[dict(repo="Test", pr=3, arquivos=["x.txt", "y.txt"]),
                                                          dict(repo="Test", pr=4, arquivos=["z.txt"])])
        vigia = self.crew.module("crew_vigia")
        self.assertIn("2 PRs em conflito precisam de LLM ou de decisão: Test#3 (x.txt, y.txt); Test#4 (z.txt)", vigia.texto(self.crew.read_events()[-1]))


if __name__ == "__main__":
    unittest.main()
