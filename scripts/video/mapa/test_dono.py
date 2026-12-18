import unittest

from scripts.video.mapa import cena, desenho, formas, travas_desenho

TELA = [1920, 1080]
CANTOS = {1: [1168, 698], 2: [1168, 698], 3: [1344, 698], 5: [1196, 714], 6: [1066, 710], 7: [1186, 702], 8: [1130, 720], 9: [1114, 588]}


def sob_o_dono(dados, dono=None):
    feita = cena.Cena(dados)
    estilo = {**desenho.estilo(), "canto_da_camera": [[*(dono or dados["dono"]), *TELA]]}
    return travas_desenho.fora_da_camera(feita.documento(feita.nome), estilo)


def carregar(n):
    return cena.ler(cena.CENAS / f"parte-1-cena-{n}.json").dados


class CantoDoDono(unittest.TestCase):
    def test_cada_cena_guarda_o_canto_do_recorte_do_dono_da_v5(self):
        for n, canto in CANTOS.items():
            self.assertEqual(carregar(n)["dono"], canto, n)

    def test_nenhuma_peca_entra_no_canto_do_dono(self):
        for n in CANTOS:
            with self.subTest(cena=n):
                self.assertEqual(sob_o_dono(carregar(n)), [])

    def test_mutante_texto_dentro_do_canto_da_cena_6_e_acusado(self):
        dados = carregar(6)
        dados["passos"][-1]["pecas"].append({"tipo": "texto", "xy": [1100, 740], "texto": "x"})
        self.assertEqual(len(sob_o_dono(dados)), 1)

    def test_mutante_a_ponta_de_6_px_da_cena_8_e_acusada(self):
        dados = carregar(8)
        dados["passos"][-1]["pecas"].append({"tipo": "texto", "xy": [130, 664], "escala": 1.0, "texto": "x" * 60})
        self.assertTrue(any("6 px" in a or " px embaixo" in a for a in sob_o_dono(dados)))

    def test_mutante_arrumacao_antiga_da_cena_9_fica_sob_o_dono(self):
        dados = carregar(9)
        dados["passos"][-1]["pecas"].append({"tipo": "sub", "xy": [1040, 633], "texto": "agents, triggers and brakes on GitHub Actions"})
        self.assertNotEqual(sob_o_dono(dados), [])
        self.assertEqual(sob_o_dono(dados, [1168, 698]), [])


if __name__ == "__main__":
    unittest.main()
