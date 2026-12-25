import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from domain_name import check_domain  # noqa: E402

LONGO = ".".join(["a" * 63] * 3)


class CheckDomain(unittest.TestCase):
    def test_devolve_em_minusculas(self):
        self.assertEqual(check_domain("Ex-1.SHOP"), "ex-1.shop")
        self.assertEqual(check_domain("a.b.xn--p1ai"), "a.b.xn--p1ai")

    def test_limites_de_tamanho(self):
        self.assertEqual(check_domain("a" * 63 + ".shop"), "a" * 63 + ".shop")
        self.assertEqual(len(check_domain(LONGO + "." + "a" * 61)), 253)
        for nome in ("a" * 64 + ".shop", "ex." + "a" * 64, LONGO + "." + "a" * 62):
            with self.subTest(nome=nome), self.assertRaises(ValueError):
                check_domain(nome)

    def test_recusa_o_que_nao_e_rotulo(self):
        ruins = ["", "shop", ".shop", "ex.", "ex..shop", "ex.shop.", "-ex.shop", "ex-.shop", "ex.-shop", "ex.shop-", "../ex.shop", "ex.shop/..", "ex/a.shop",
                 "ex.shop\n", " ex.shop", "ex .shop", "ex_a.shop", "ex.shop?x=1", "ex.shop#a", "ex%2e.shop", "\u00e9.shop", "\u212a.shop", "\u0661.shop", "ex;id.shop", "*.shop", "ex.shop\0"]
        for nome in ruins:
            with self.subTest(nome=nome), self.assertRaises(ValueError):
                check_domain(nome)


if __name__ == "__main__":
    unittest.main()
