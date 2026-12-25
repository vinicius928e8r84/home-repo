import contextlib
import io
import types
import unittest

from scripts import crew_worktree


class CriarWorktree(unittest.TestCase):
    def criar(self, resposta):
        chamadas = []

        def run(passo, comando):
            chamadas.append(comando)
            return "abc\n"

        dependencias = types.SimpleNamespace(ligar_ou_avisar=lambda arvore: chamadas.append(arvore) or resposta)
        crew_worktree.crew = types.SimpleNamespace(run=run, module=lambda nome: dependencias)
        self.addCleanup(setattr, crew_worktree, "crew", None)
        erro = io.StringIO()
        with contextlib.redirect_stderr(erro):
            sha = crew_worktree.criar("/repo", "pi/x", "/wt", "origin/main")
        return sha, chamadas, erro.getvalue()

    def test_a_worktree_nasce_ligada(self):
        sha, chamadas, erro = self.criar((True, "ligada"))
        self.assertEqual(sha, "abc")
        self.assertEqual(chamadas[0][3:5], ["worktree", "add"])
        self.assertEqual(chamadas[1], "/wt")
        self.assertEqual(erro, "")

    def test_falha_na_instalacao_avisa_e_o_worker_abre(self):
        sha, _, erro = self.criar((False, "FALHOU: sem rede"))
        self.assertEqual(sha, "abc")
        self.assertIn("sem rede", erro)


if __name__ == "__main__":
    unittest.main()
