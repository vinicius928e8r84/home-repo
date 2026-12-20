import unittest

from scripts.video.montar import mapa_de_tempo as m

VELHO = [("f", 0.0, 4.0, 0.0, 4.0), ("f", 10.0, 14.0, 4.0, 8.0)]
NOVO_CORTADO = [("f", 0.0, 3.0, 0.0, 3.0), ("f", 3.5, 4.0, 3.0, 3.5), ("f", 10.0, 14.0, 3.5, 7.5)]
NOVO_RAPIDO = [("f", 0.0, 4.0, 0.0, 2.0), ("f", 10.0, 14.0, 2.0, 4.0)]


class FuncaoDeTempo(unittest.TestCase):
    def test_sem_mudanca_e_identidade(self):
        p = m.construir(VELHO, VELHO)
        for t in (0.0, 1.5, 4.0, 6.2, 8.0):
            self.assertAlmostEqual(m.converter(p, t), t)

    def test_trecho_cortado_sai_do_mesmo_intervalo(self):
        p = m.construir(VELHO, NOVO_CORTADO)
        self.assertEqual([(round(a, 3), round(b, 3)) for a, b in m.cortes(p, 8.0)], [(3.0, 3.5)])
        self.assertAlmostEqual(m.converter(p, 2.0), 2.0)
        self.assertAlmostEqual(m.converter(p, 3.25), 3.0)
        self.assertAlmostEqual(m.converter(p, 3.75), 3.25)
        self.assertAlmostEqual(m.converter(p, 6.0), 5.5)

    def test_trecho_acelerado_encolhe_pelo_mesmo_fator(self):
        p = m.construir(VELHO, NOVO_RAPIDO)
        self.assertAlmostEqual(m.converter(p, 2.0), 1.0)
        self.assertAlmostEqual(m.converter(p, 8.0), 4.0)
        self.assertEqual(m.cortes(p, 8.0), [])
        self.assertEqual(m.pecas_da_janela(p, 0.0, 8.0), [(0.0, 4.0, 0.5), (4.0, 8.0, 0.5)])

    def test_janelas_viram_as_novas(self):
        p = m.construir(VELHO, NOVO_CORTADO)
        self.assertEqual(m.janelas_novas({"cena-01": [0.0, 4.0], "cena-02": [4.0, 8.0]}, p), {"cena-01": [0.0, 3.5], "cena-02": [3.5, 7.5]})

    def test_filtro_corta_e_concatena_as_pecas_com_o_fator(self):
        f = m.filtro([(0.0, 3.0, 1.0), (3.5, 4.0, 0.5)])
        self.assertIn("trim=start=3.5000:end=4.0000,setpts=(PTS-STARTPTS)*0.500000", f)
        self.assertIn("concat=n=2:v=1:a=0[o]", f)
        self.assertTrue(m.filtro([(0.0, 1.0, 1.0)]).endswith("[v0]null[o]"))


if __name__ == "__main__":
    unittest.main()
