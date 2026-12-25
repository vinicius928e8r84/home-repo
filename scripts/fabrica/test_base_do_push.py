import unittest

from scripts.freios.instalar import RAIZ

FLUXO = (RAIZ / ".github/workflows/fabrica.yml").read_text(encoding="utf-8")


class BaseDoPush(unittest.TestCase):
    def test_push_na_main_compara_com_o_commit_anterior_e_nao_com_a_propria_main(self):
        passo = FLUXO[FLUXO.index("      - name: Freios\n"):].split("\n      - ")[0]
        self.assertIn("ANTES: ${{ github.event_name == 'push' && github.event.before || '' }}", passo)
        self.assertIn('--base "$BASE_DO_LINT"', passo)
        self.assertIn('BASE_DO_LINT="${ANTES:-origin/$BASE}"', passo)

    def test_pr_com_varios_pushes_usa_sempre_a_base_da_pr_e_nunca_o_before(self):
        passo = FLUXO[FLUXO.index("      - name: Freios\n"):].split("\n      - ")[0]
        self.assertNotIn("ANTES: ${{ github.event.before }}", passo)
        self.assertIn("github.event_name == 'push' &&", passo)


if __name__ == "__main__":
    unittest.main()
