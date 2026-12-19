import unittest

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_ritmo import _P, _fala


def _pedido(P, *quais):
    for i in quais:
        P.trechos[i]["dono_pediu"] = True
    return P


@exige_numpy
class DonoPediuMaisRapido(unittest.TestCase):
    def test_trecho_pedido_passa_de_185_sem_violar(self):
        from scripts.video.montar.ritmo import regra_ritmo
        self.assertEqual(len(regra_ritmo(_P((1.2, _fala(167))))[0]), 1)
        self.assertEqual(regra_ritmo(_pedido(_P((1.2, _fala(167))), 0))[0], [])

    def test_trecho_pedido_nao_passa_do_teto_de_aceleracao(self):
        from scripts.video.montar.ritmo import regra_ritmo
        P = _pedido(_P((1.31, _fala(150))), 0)
        viol = regra_ritmo(P)[0]
        self.assertEqual(len(viol), 1)
        self.assertIn("1.30", viol[0])

    def test_proposta_nao_desfaz_o_pedido_e_nao_pede_para_apertar(self):
        from scripts.video.montar.ritmo import propor
        P = _pedido(_P((1.2, _fala(167)), (1.2, _fala(167))), 0)
        linhas = propor(P)["trechos"]
        self.assertEqual(linhas[0]["proposta"], 1.2)
        self.assertFalse(linhas[0]["sem_saida"])
        self.assertIn("dono pediu", linhas[0]["motivo"])
        self.assertLess(linhas[1]["proposta"], 1.2)

    def test_parte_le_o_pedido_do_take(self):
        import inspect
        from scripts.video.montar import parte
        self.assertIn('"dono_pediu": bool(t.get("dono_pediu"))', inspect.getsource(parte.Parte._trecho))


if __name__ == "__main__":
    unittest.main()
