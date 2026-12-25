import unittest

from scripts.freios.instalar import RAIZ

FLUXO = (RAIZ / ".github/workflows/fabrica.yml").read_text(encoding="utf-8")


class BaseDoPush(unittest.TestCase):
    def test_push_na_main_compara_com_o_commit_anterior_e_nao_com_a_propria_main(self):
        passo = FLUXO[FLUXO.index("      - name: Freios\n"):].split("\n      - ")[0]
        self.assertIn("ANTES: ${{ github.event.before }}", passo)
        self.assertIn('--base "$BASE_DO_LINT"', passo)
        self.assertIn('BASE_DO_LINT="${ANTES:-origin/$BASE}"', passo)


if __name__ == "__main__":
    unittest.main()
