import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.fabrica import agente
from scripts.freios.instalar import RAIZ

FLUXO = (RAIZ / ".github/workflows/agente.yml").read_text(encoding="utf-8")
CHAMADA = (Path(agente.__file__).with_name("chamada-agente.yml")).read_text(encoding="utf-8")
ROTULOS = {"implementar": "ready-for-agent", "revisar": "ready-for-review"}


def cabecalho(*caminhos):
    return "".join(f"diff --git a/{c} b/{c}\n--- a/{c}\n+++ b/{c}\n@@ -1 +1 @@\n-x\n+y\n" for c in caminhos)


def trecho(nome):
    corpo = FLUXO[FLUXO.index(f"\n  {nome}:\n"):]
    fim = re.search(r"\n  \w+:\n", corpo[3 + len(nome):])
    return corpo[: fim.start() + 3 + len(nome)] if fim else corpo


class Decidir(unittest.TestCase):
    def test_label_do_agente_posta_por_quem_escreve_implementa(self):
        for permissao in ("admin", "maintain", "write"):
            self.assertEqual(agente.decidir("issues", "ready-for-agent", ROTULOS, permissao), "implementar")

    def test_label_de_revisao_numa_pr_revisa(self):
        self.assertEqual(agente.decidir("pull_request", "ready-for-review", ROTULOS, "write"), "revisar")

    def test_quem_so_le_ou_nao_e_colaborador_nao_dispara(self):
        for permissao in ("read", "triage", "none", ""):
            self.assertEqual(agente.decidir("issues", "ready-for-agent", ROTULOS, permissao), "")

    def test_pr_de_fork_nao_dispara(self):
        self.assertEqual(agente.decidir("pull_request", "ready-for-review", ROTULOS, "write", fork=True), "")

    def test_outra_label_ou_outro_evento_nao_dispara(self):
        self.assertEqual(agente.decidir("issues", "bug", ROTULOS, "admin"), "")
        self.assertEqual(agente.decidir("issues", "ready-for-review", ROTULOS, "admin"), "")
        self.assertEqual(agente.decidir("push", "ready-for-agent", ROTULOS, "admin"), "")


class MudancaDoAgente(unittest.TestCase):
    def test_o_que_o_agente_nao_pode_alterar_e_recusado(self):
        for caminho in (".github/workflows/fabrica.yml", "scripts/freios/limites.json", "scripts/fabrica/lista.json", ".githooks/pre-commit",
                        "AGENTS.md", ".git/config", "../fora", "/etc/x", ".GitHub/x"):
            with self.subTest(caminho=caminho):
                self.assertTrue(agente.proibidos(cabecalho(caminho)))

    def test_codigo_comum_passa(self):
        self.assertEqual(agente.proibidos(cabecalho("src/app.py", "docs/guia.md")), [])

    def test_renomear_para_dentro_das_travas_e_recusado(self):
        patch = "diff --git a/x.py b/.github/x.py\nsimilarity index 100%\nrename from x.py\nrename to .github/x.py\n"
        self.assertTrue(agente.proibidos(patch))

    def test_nome_entre_aspas_e_link_simbolico_sao_recusados(self):
        self.assertTrue(agente.proibidos('diff --git "a/x\\n.py" "b/x\\n.py"\n'))
        self.assertTrue(agente.proibidos(cabecalho("a.py") + "new file mode 120000\n"))

    def test_conferir_recusa_vazio_e_aceita_codigo_comum(self):
        with TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "p.patch"
            arquivo.write_text("", encoding="utf-8")
            self.assertEqual(agente.conferir(arquivo), 1)
            arquivo.write_text(cabecalho("src/a.py"), encoding="utf-8")
            self.assertEqual(agente.conferir(arquivo), 0)


class Fluxo(unittest.TestCase):
    def test_so_os_passos_separados_escrevem(self):
        for nome in ("liberar", "implementar", "revisar"):
            self.assertNotRegex(trecho(nome), r"(write|\bsecrets\.GITHUB_TOKEN)")
        self.assertIn("contents: write", trecho("abrir_pr"))
        self.assertIn("pull-requests: write", trecho("comentar"))

    def test_o_agente_roda_sem_token_e_a_issue_entra_como_dado(self):
        for passo in ("      - name: Agente\n", "      - name: Agente revisor\n"):
            bloco = FLUXO[FLUXO.index(passo):].split("\n      - ")[0]
            self.assertNotIn("GH_TOKEN", bloco)
            self.assertNotIn("github.token", bloco)
        for corpo in re.findall(r"(?m)^\s+run: (?:\|\n((?:\s{10,}.*\n)+)|(.*)$)", FLUXO):
            self.assertNotIn("${{", "".join(corpo))

    def test_limite_de_tempo_uma_execucao_por_issue_e_sem_pull_request_target(self):
        self.assertIn("timeout-minutes: ${{ inputs.minutos }}", trecho("implementar"))
        self.assertIn("cancel-in-progress: false", trecho("implementar"))
        self.assertNotIn("pull_request_target", FLUXO + CHAMADA)

    def test_o_chamador_usa_as_labels_do_roteiro_e_a_etiqueta_v0(self):
        self.assertIn("default: ready-for-agent", FLUXO)
        self.assertIn("types: [labeled]", CHAMADA)
        self.assertIn("agente.yml@v0\n", CHAMADA)


if __name__ == "__main__":
    unittest.main()
