import unittest

from scripts import crew


class BriefRegrasPorTipo(unittest.TestCase):
    def brief(self, tipo):
        meta = dict(task="t", type=tipo, request="r", done_when="d", worktree="/w", repo="x", branch="b",
                    base="origin/main", report="/r.md")
        return crew.BRIEF.format(home="/h", context_block="", **meta)

    def test_implement_manda_rodar_mutantes_e_dizer_quais_morreram(self):
        texto = self.brief("implement")
        self.assertIn("rode 1 ou 2 mutantes no seu diff", texto)
        self.assertIn("quais mutantes morreram", texto)

    def test_review_manda_diff_da_saida_teste_por_mutante_e_a_suite(self):
        texto = self.brief("review")
        self.assertIn("toda PR de velocidade exige o diff da saída contra o caminho antigo", texto)
        self.assertIn("resultado diferente do caminho de hoje é regressão", texto)
        self.assertIn("um teste que mata cada mutante", texto)
        self.assertIn("a suíte exata que você rodou", texto)


if __name__ == "__main__":
    unittest.main()
