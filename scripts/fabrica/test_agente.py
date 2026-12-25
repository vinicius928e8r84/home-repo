import importlib.util
import re
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.fabrica import agente
from scripts.freios.instalar import RAIZ

FLUXO = (RAIZ / ".github/workflows/agente.yml").read_text(encoding="utf-8")


def bruto(*registros):
    return "".join(f":{antes} {depois} {'a' * 40} {'b' * 40} M\0{caminho}\0" for caminho, antes, depois in registros)


def comum(*caminhos):
    return bruto(*((c, "100644", "100644") for c in caminhos))


def trecho(nome):
    corpo = FLUXO[FLUXO.index(f"\n  {nome}:\n"):]
    fim = re.search(r"\n  \w+:\n", corpo[3 + len(nome):])
    return corpo[: fim.start() + 3 + len(nome)] if fim else corpo


class Decidir(unittest.TestCase):
    def test_so_label_do_agente_posta_por_quem_escreve_dispara(self):
        casos = [("issues", "ready-for-agent", p, "implementar") for p in ("admin", "maintain", "write")]
        casos += [("issues", "ready-for-agent", p, "") for p in ("read", "triage", "none", "")]
        casos += [("issues", "bug", "admin", ""), ("pull_request", "ready-for-agent", "admin", "")]
        for evento, rotulo, permissao, esperado in casos:
            with self.subTest(evento=evento, rotulo=rotulo, permissao=permissao):
                self.assertEqual(agente.decidir(evento, rotulo, "ready-for-agent", permissao), esperado)


class MudancaDoAgente(unittest.TestCase):
    def test_o_que_o_agente_nao_pode_alterar_e_recusado(self):
        for caminho in (".github/a.yml", "scripts/freios/a", "scripts/fabrica/a", ".githooks/a", "AGENTS.md", ".git/config", "../a",
                        ".GitHub/a", ".pi/a", ".claude/settings.json", "sub/AGENTS.md", "x/claude.md", "model_routing.json",
                        "scripts/crew.py", "scripts/crew_x.py", ".gitmodules"):
            with self.subTest(caminho=caminho):
                self.assertEqual(agente.proibidos(comum(caminho)), [caminho])

    def test_link_simbolico_e_submodulo_sao_recusados_nos_dois_lados(self):
        for antes, depois in (("000000", "120000"), ("120000", "000000"), ("000000", "160000"), ("100644", "120000")):
            with self.subTest(antes=antes, depois=depois):
                self.assertEqual(agente.proibidos(bruto(("a.py", antes, depois))), ["a.py"])

    def test_codigo_comum_passa(self):
        self.assertEqual(agente.proibidos(comum("src/app.py", "docs/guia.md", "scripts/outro.py")), [])

    def test_conferir_recusa_vazio_e_aceita_codigo_comum(self):
        with TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "p.raw"
            for texto, esperado in (("", 1), (comum("src/a.py"), 0), (comum("AGENTS.md"), 1)):
                arquivo.write_text(texto, encoding="utf-8")
                self.assertEqual(agente.conferir(arquivo), esperado)


class ComGitDeVerdade(unittest.TestCase):
    def setUp(self):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.git("init", "-q")
        for nome in ("AGENTS.md", "ok.py"):
            (self.pasta / nome).write_text("x\n", encoding="utf-8")
        (self.pasta / "scripts/freios").mkdir(parents=True)
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")

    def git(self, *args, entrada=None):
        return subprocess.run(["git", *args], cwd=self.pasta, input=entrada, capture_output=True, text=True, check=True).stdout

    def recusado(self, patch):
        self.git("apply", "--index", "-", entrada=patch)
        saida = self.pasta / "real.raw"
        saida.write_text(self.git("diff", "--cached", "--raw", "-z", "--no-renames", "HEAD"), encoding="utf-8")
        return agente.conferir(saida) == 1

    def test_patch_sem_a_linha_diff_git_que_muda_agents_md(self):
        self.assertTrue(self.recusado("--- a/AGENTS.md\n+++ b/AGENTS.md\n@@ -1 +1 @@\n-x\n+y\n"))

    def test_patch_sem_a_linha_diff_git_que_cria_arquivo_nos_freios(self):
        self.assertTrue(self.recusado("--- /dev/null\n+++ b/scripts/freios/novo.py\n@@ -0,0 +1 @@\n+y\n"))

    def test_renomear_um_arquivo_comum_para_claude_md(self):
        self.assertTrue(self.recusado("diff --git a/ok.py b/CLAUDE.md\nsimilarity index 100%\nrename from ok.py\nrename to CLAUDE.md\n"))

    def test_cabecalho_que_mente_sobre_o_caminho(self):
        self.assertTrue(self.recusado("diff --git a/ok.py b/ok.py\n--- a/AGENTS.md\n+++ b/AGENTS.md\n@@ -1 +1 @@\n-x\n+y\n"))

    def test_mudanca_comum_passa(self):
        self.assertFalse(self.recusado("--- a/ok.py\n+++ b/ok.py\n@@ -1 +1 @@\n-x\n+y\n"))


class Fluxo(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("yaml"), "sem PyYAML")
    def test_o_fluxo_e_yaml_valido_com_os_tres_jobs_esperados(self):
        import yaml

        self.assertEqual(list(yaml.safe_load(FLUXO)["jobs"]), ["liberar", "implementar", "abrir_pr"])

    def test_so_os_passos_separados_escrevem(self):
        for nome in ("liberar", "implementar"):
            self.assertNotRegex(trecho(nome), r"(write|\bsecrets\.GITHUB_TOKEN)")
        self.assertIn("contents: write", trecho("abrir_pr"))
        self.assertIn("--draft", trecho("abrir_pr"))

    def test_o_job_que_escreve_confere_o_que_o_git_diz_antes_do_commit_com_codigo_da_fabrica(self):
        passo = trecho("abrir_pr")
        confere = 'git diff --cached --raw -z --no-renames HEAD > "$RUNNER_TEMP/real.raw"'
        self.assertLess(passo.index("git apply --index"), passo.index(confere))
        self.assertLess(passo.index(confere), passo.index("git switch"))
        self.assertIn('python3 -I ../fabrica/scripts/fabrica/agente.py conferir "$RUNNER_TEMP/real.raw"', passo)

    def test_o_commit_tem_a_autoria_que_o_freio_autoria_exige(self):
        passo = trecho("abrir_pr")
        self.assertIn('GIT_AUTHOR_EMAIL="$dono_id+$DONO@users.noreply.github.com"', passo)
        self.assertIn("GIT_COMMITTER_EMAIL=noreply@github.com", passo)
        self.assertNotIn("Co-authored-by", passo)

    def test_a_pr_do_agente_nasce_com_a_fabrica_rodando_sem_clique(self):
        passo = trecho("abrir_pr")
        self.assertIn("actions: write", passo)
        self.assertIn("--event pull_request --status action_required", passo)
        self.assertIn('gh api -X POST "repos/$REPO/actions/runs/$id/approve"', passo)
        self.assertLess(passo.index("gh pr create"), passo.index("/approve"))
        self.assertNotIn("actions: write", trecho("implementar"))
        self.assertNotIn("workflow run", passo)
        self.assertNotRegex(FLUXO, r"gh pr (review|merge)|gh api[^\n]*(reviews|merge)")

    def test_o_agente_roda_sem_token_e_a_issue_entra_como_dado(self):
        bloco = FLUXO[FLUXO.index("      - name: Agente\n"):].split("\n      - ")[0]
        self.assertNotIn("GH_TOKEN", bloco)
        self.assertNotIn("github.token", bloco)
        for corpo in re.findall(r"(?m)^\s+run: (?:\|\n((?:\s{10,}.*\n)+)|(.*)$)", FLUXO):
            self.assertNotIn("${{", "".join(corpo))

    def test_limite_de_tempo_uma_execucao_por_issue_e_sem_pull_request_target(self):
        self.assertIn("timeout-minutes: 30", trecho("implementar"))
        self.assertIn("cancel-in-progress: false", trecho("implementar"))
        self.assertNotIn("pull_request_target", FLUXO)


if __name__ == "__main__":
    unittest.main()
