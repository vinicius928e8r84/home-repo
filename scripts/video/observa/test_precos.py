import unittest

from scripts.video.observa import exemplo, precos


class Custo(unittest.TestCase):
    def test_opus_soma_entrada_saida_e_os_dois_caches(self):
        achado = precos.custo(exemplo.TABELA, "claude-opus-5-5", exemplo.UM_MILHAO)
        self.assertEqual(achado, {"usd": 36.75, "brl": 183.75, "preco": "lista"})

    def test_fable_vale_o_preco_do_opus(self):
        self.assertEqual(precos.custo(exemplo.TABELA, "claude-bridge/claude-fable-5-2", exemplo.UM_MILHAO)["usd"], 36.75)

    def test_modelo_sem_preco_nao_inventa_numero(self):
        for modelo in ("openrouter/gpt-6.3-astra", "modelo-novo", None):
            self.assertEqual(precos.custo(exemplo.TABELA, modelo, exemplo.UM_MILHAO), {"usd": None, "brl": None, "preco": "desconhecido"})

    def test_ciclo_de_igual_a_nao_trava(self):
        tabela = {**exemplo.TABELA, "modelos": {"a": {"igual_a": "b"}, "b": {"igual_a": "a"}}}
        self.assertIsNone(precos.preco_do_modelo(tabela, "a"))

    def test_tabela_do_repo_traz_o_aviso_o_cambio_e_o_astra_sem_numero(self):
        tabela = precos.carregar()
        self.assertEqual(tabela["cambio_brl"], 5.70)
        self.assertIn("estimativa", tabela["aviso"])
        self.assertIsNone(tabela["modelos"]["gpt-6.3-astra"])
        self.assertEqual(tabela["modelos"]["claude-fable-5-2"], {"igual_a": "claude-opus-5-5"})
        self.assertEqual(precos.preco_do_modelo(tabela, "claude-sonnet-5-5"), {"entrada": 3.0, "saida": 15.0})
        self.assertEqual(precos.preco_do_modelo(tabela, "claude-opus-5-5"), {"entrada": 5.0, "saida": 25.0})
        self.assertEqual(precos.preco_do_modelo(tabela, "claude-bridge/claude-fable-5-2"), {"entrada": 5.0, "saida": 25.0})


if __name__ == "__main__":
    unittest.main()
