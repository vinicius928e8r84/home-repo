import unittest

from scripts.pesquisa import legenda


def trecho(inicio, texto, duracao=3.0):
    return {"text": texto, "start": inicio, "duration": duracao}


TRECHOS = [trecho(0, "in this video I will show you how to build agents"), trecho(4, "subscribe and hit like"), trecho(60, "link in the description"),
           trecho(110, "so that's it thanks for watching", 4.0)]


class TestLegenda(unittest.TestCase):
    def test_palavras_ganham_tempo_dentro_do_trecho(self):
        palavras = legenda.palavras_dos_trechos(TRECHOS)
        self.assertEqual(palavras[0], {"t": 0.0, "p": "in"})
        self.assertTrue(palavras == sorted(palavras, key=lambda p: p["t"]))
        self.assertLess(palavras[10]["t"], 4)

    def test_duracao_efetiva_nao_passa_do_proximo_trecho(self):
        efetivas = legenda.duracao_efetiva([trecho(0, "a", 5.0), trecho(2, "b", 5.0)])
        self.assertEqual(efetivas, [2.0, 5.0])

    def test_gancho_marca_promessa_e_voce(self):
        g = legenda.gancho(legenda.palavras_dos_trechos(TRECHOS), "How to build agents")
        self.assertIn("promessa", g["marcas"])
        self.assertIn("voce", g["marcas"])
        self.assertEqual(g["repete_o_titulo"], 1.0)
        self.assertNotIn("link", g["texto"])

    def test_chamadas_com_posicao(self):
        achadas = legenda.chamadas(legenda.palavras_dos_trechos(TRECHOS), 120)
        link = next(c for c in achadas if c["tipo"] == "link_na_descricao")
        self.assertIn("inscrever_ou_curtir", [c["tipo"] for c in achadas])
        self.assertEqual(link["pos_pct"], 50)

    def test_fechamento_acha_resumo(self):
        self.assertTrue(legenda.fechamento(legenda.palavras_dos_trechos(TRECHOS), 115)["tem_resumo"])

    def test_ritmo_de_fala_ignora_o_silencio_e_o_bruto_nao(self):
        trechos = [trecho(i * 3, "um dois tres quatro cinco seis sete oito") for i in range(10)] + [trecho(600 + i * 3, "um dois tres quatro cinco seis sete oito") for i in range(10)]
        r = legenda.ritmo(trechos, 700)
        self.assertEqual(r["ppm_de_fala"], 160)
        self.assertEqual(r["ppm_bruto"], 14)

    def test_ritmo_sem_palavras_suficientes_fica_nulo(self):
        self.assertIsNone(legenda.ritmo([], 100)["ppm_de_fala"])

    def test_estrutura_dos_capitulos(self):
        caps = [{"inicio_s": 0, "titulo": "a"}, {"inicio_s": 60, "titulo": "b"}, {"inicio_s": 300, "titulo": "c"}]
        e = legenda.estrutura(caps, 600)
        self.assertEqual((e["n_capitulos"], e["primeiro_capitulo_s"]), (3, 60))
        self.assertEqual(legenda.estrutura([], 600)["n_capitulos"], 0)

    def test_analisar_junta_tudo(self):
        r = legenda.analisar(TRECHOS, {"titulo": "How to build agents", "duracao_s": 120, "capitulos": []})
        self.assertEqual(set(r), {"ritmo", "gancho", "chamadas", "fechamento", "estrutura"})


if __name__ == "__main__":
    unittest.main()
