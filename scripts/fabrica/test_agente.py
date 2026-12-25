import importlib.util
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.fabrica import agente
from scripts.freios.instalar import RAIZ

FLUXO = (RAIZ / ".github/workflows/agente.yml").read_text(encoding="utf-8")


def cabecalho(*caminhos):
    return "".join(f"diff --git a/{c} b/{c}\n--- a/{c}\n+++ b/{c}\n@@ -1 +1 @@\n-x\n+y\n" for c in caminhos)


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
        for caminho in (".github/a.yml", "scripts/freios/a", "scripts/fabrica/a", ".githooks/a", "AGENTS.md", ".git/config", "../a", "/a", ".GitHub/a"):
            with self.subTest(caminho=caminho):
                self.assertTrue(agente.proibidos(cabecalho(caminho)))

    def test_renomear_para_dentro_das_travas_e_recusado(self):
        self.assertTrue(agente.proibidos("diff --git a/x.py b/.github/x.py\nrename to .github/x.py\n"))

    def test_nome_entre_aspas_e_link_simbolico_sao_recusados(self):
        self.assertTrue(agente.proibidos('diff --git "a/x\\n.py" "b/x\\n.py"\n'))
        self.assertTrue(agente.proibidos(cabecalho("a.py") + "new file mode 120000\n"))

    def test_conferir_recusa_vazio_e_aceita_codigo_comum(self):
        with TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "p.patch"
            for texto, esperado in (("", 1), (cabecalho("src/a.py"), 0)):
                arquivo.write_text(texto, encoding="utf-8")
                self.assertEqual(agente.conferir(arquivo), esperado)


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

    def test_a_pr_do_agente_nasce_com_a_fabrica_rodada_por_dispatch_no_ramo(self):
        self.assertIn("actions: write", trecho("abrir_pr"))
        self.assertIn('gh workflow run fabrica.yml --ref "$ramo"', trecho("abrir_pr"))
        self.assertNotIn("actions: write", trecho("implementar"))
        self.assertIn("workflow_dispatch:", (RAIZ / "scripts/fabrica/chamada.yml").read_text(encoding="utf-8"))
        self.assertIn("github.event_name == 'workflow_dispatch' && github.event.repository.default_branch", (RAIZ / ".github/workflows/fabrica.yml").read_text(encoding="utf-8"))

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
