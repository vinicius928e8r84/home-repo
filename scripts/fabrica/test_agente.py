import re
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.fabrica import agente
from scripts.freios.instalar import RAIZ

FLUXO = (RAIZ / ".github/workflows/agente.yml").read_text(encoding="utf-8")


class Decidir(unittest.TestCase):
    def test_so_a_label_do_agente_posta_por_quem_escreve_dispara(self):
        casos = [("issues", "ready-for-agent", p, "implementar") for p in ("admin", "maintain", "write")]
        casos += [("issues", "ready-for-agent", p, "") for p in ("read", "triage", "none", "")]
        casos += [("issues", "bug", "admin", ""), ("pull_request", "ready-for-agent", "admin", "")]
        for evento, rotulo, permissao, esperado in casos:
            with self.subTest(evento=evento, rotulo=rotulo, permissao=permissao):
                self.assertEqual(agente.decidir(evento, rotulo, "ready-for-agent", permissao), esperado)


def bruto(*registros):
    return "".join(f":{antes} {depois} {'a' * 40} {'b' * 40} M\0{caminho}\0" for caminho, antes, depois in registros)


def comum(*caminhos):
    return bruto(*((c, "100644", "100644") for c in caminhos))


class Protegidos(unittest.TestCase):
    def test_cada_prefixo_protegido_e_recusado_em_qualquer_caixa(self):
        esperados = (".github/", "scripts/freios/", "scripts/fabrica/", "scripts/crew", ".githooks/", ".agents/skills/", ".git/",
                     ".pi/", ".claude/", ".gitmodules", ".gitattributes", "model_routing.json", "repos.json")
        for prefixo in esperados:
            for caminho in (prefixo + "x", (prefixo + "x").upper()):
                with self.subTest(caminho=caminho):
                    self.assertEqual(agente.proibidos(comum(caminho)), [caminho])

    def test_nomes_de_instrucao_em_qualquer_pasta(self):
        for caminho in ("AGENTS.md", "a/b/Claude.md"):
            self.assertEqual(agente.proibidos(comum(caminho)), [caminho])

    def test_link_simbolico_e_submodulo_em_qualquer_lado_e_barra_com_pontos(self):
        for antes, depois in (("120000", "100644"), ("100644", "120000"), ("160000", "100644"), ("100644", "160000")):
            self.assertEqual(agente.proibidos(bruto(("ok.txt", antes, depois))), ["ok.txt"])
        self.assertEqual(agente.proibidos(comum("a/../b.txt")), ["a/../b.txt"])

    def test_parecido_com_protegido_mas_comum_passa(self):
        self.assertEqual(agente.proibidos(comum("githubx/a.py", "docs/agents.txt", "src/.github.md")), [])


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

    def test_renomear_um_arquivo_comum_para_claude_md(self):
        self.assertTrue(self.recusado("diff --git a/ok.py b/CLAUDE.md\nsimilarity index 100%\nrename from ok.py\nrename to CLAUDE.md\n"))

    def test_mudanca_comum_passa(self):
        self.assertFalse(self.recusado("--- a/ok.py\n+++ b/ok.py\n@@ -1 +1 @@\n-x\n+y\n"))


def passo(nome):
    inicio = FLUXO.index(f"\n  {nome}:\n")
    return FLUXO[inicio:].split("\n\n  ")[0]


class Fluxo(unittest.TestCase):
    def test_so_o_job_que_escreve_tem_escrita_e_nunca_aprova_nem_mescla(self):
        for nome in ("liberar", "implementar"):
            self.assertNotRegex(passo(nome), r"write")
        self.assertIn("contents: write", passo("abrir_pr"))
        self.assertIn("--draft", passo("abrir_pr"))
        self.assertNotRegex(FLUXO, r"gh pr (review|merge)|gh api[^\n]*(reviews|merge)|pull_request_target")

    def test_o_job_que_escreve_confere_depois_de_aplicar_e_antes_do_commit_com_codigo_da_fabrica(self):
        escreve = passo("abrir_pr")
        confere = 'git diff --cached --raw -z --no-renames HEAD > "$RUNNER_TEMP/real.raw"'
        self.assertLess(escreve.index("git apply --index"), escreve.index(confere))
        self.assertLess(escreve.index(confere), escreve.index("git switch"))
        self.assertIn('python3 -I ../fabrica/scripts/fabrica/agente.py conferir "$RUNNER_TEMP/real.raw"', escreve)

    def test_a_aprovacao_da_execucao_e_sempre_de_gente(self):
        self.assertNotIn("actions: write", FLUXO)
        self.assertNotIn("/approve", FLUXO)
        self.assertNotRegex(FLUXO, r"gh (run|workflow)")
        self.assertIn("Approve and run workflows", passo("abrir_pr"))
        self.assertIn('GIT_AUTHOR_EMAIL="$dono_id+$DONO@users.noreply.github.com"', passo("abrir_pr"))

    def test_o_agente_roda_sem_token_e_a_issue_entra_como_dado_e_ha_limites(self):
        agente_ = FLUXO[FLUXO.index("      - name: Agente\n"):].split("\n      - ")[0]
        self.assertNotIn("GH_TOKEN", agente_ + passo("implementar").split("- name: Agente")[0])
        for corpo in re.findall(r"(?m)^\s+run: (?:\|\n((?:\s{10,}.*\n)+)|(.*)$)", FLUXO):
            self.assertNotIn("${{", "".join(corpo))
        self.assertIn("timeout-minutes: 30", passo("implementar"))
        self.assertIn("cancel-in-progress: false", passo("implementar"))


if __name__ == "__main__":
    unittest.main()
