import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao

RT = _padrao().ritmo


def _w(w, s, e):
    return {"w": w, "s": s, "e": e}


@exige_numpy
class JanelaDoCorte(unittest.TestCase):
    def test_o_corte_comeca_depois_do_fim_da_palavra_mais_a_margem(self):
        from scripts.video.montar import corte_pausa
        ini, fim = corte_pausa.janela([_w("on.", 0.5, 0.9), _w("okay", 2.5, 2.9)], (0.92, 2.4), RT, (0.16, 0.14))
        self.assertGreaterEqual(ini, 0.9 + RT.margem_cauda - 1e-9)
        self.assertLessEqual(fim, 2.5 - RT.margem_cabeca + 1e-9)

    def test_mutante_corte_que_so_obedece_o_silencio_cortaria_a_cauda_da_palavra(self):
        from scripts.video.montar import corte_pausa
        ini, _ = corte_pausa.janela([_w("on.", 0.5, 1.2)], (0.92, 2.4), RT, (0.07, 0.14))
        self.assertGreaterEqual(ini, 1.2 + RT.margem_cauda - 1e-9)

    def test_palavra_dentro_do_silencio_medido_cancela_o_corte(self):
        from scripts.video.montar import corte_pausa
        self.assertIsNone(corte_pausa.janela([_w("a", 0.5, 0.9), _w("um", 1.0, 1.3), _w("b", 2.5, 2.9)], (0.92, 2.4), RT, (0.07, 0.14)))

    def test_janela_menor_que_o_minimo_nao_corta(self):
        from scripts.video.montar import corte_pausa
        self.assertIsNone(corte_pausa.janela([_w("a", 0.5, 0.9)], (0.92, 1.2), RT, (0.07, 0.14)))


@exige_numpy
class RostoParado(unittest.TestCase):
    def test_escolhe_o_par_de_quadros_mais_parecido(self):
        from scripts.video.montar import corte_pausa
        melhor = corte_pausa.escolher((1.0, 2.0), lambda a, b: abs(a - 1.06), RT)
        self.assertAlmostEqual(melhor[0], 1.06, places=2)
        self.assertAlmostEqual(melhor[1] - melhor[0], 1.0 - RT.folga_do_salto, places=6)

    def test_mutante_sem_medida_do_rosto_fica_na_borda_da_janela(self):
        from scripts.video.montar import corte_pausa
        self.assertEqual(corte_pausa.escolher((1.0, 2.0), None, RT), (1.0, 2.0, None))

    def test_salto_visivel_marca_o_corte_para_esconder_com_troca_de_zoom(self):
        from scripts.video.montar import corte_pausa
        from scripts.video.montar.plano import _troca_o_zoom
        self.assertEqual(corte_pausa.tipo_do_corte("h", RT.salto_visivel + 1, RT), "h!")
        self.assertEqual(corte_pausa.tipo_do_corte("h", RT.salto_visivel - 1, RT), "h")
        segs = [{"k": 0, "j": 0, "fim": "h!"}, {"k": 0, "j": 1, "fim": "."}]
        self.assertTrue(_troca_o_zoom(segs, 1, (0.5, {(0, 1): 0.5}), RT))
        segs[0]["fim"] = "h"
        self.assertFalse(_troca_o_zoom(segs, 1, (0.5, {(0, 1): 0.5}), RT))


@exige_numpy
class CortesJeL(unittest.TestCase):
    def test_marca_l_depois_de_fim_de_frase_e_j_depois_de_hesitacao(self):
        from scripts.video.montar import corte_pausa
        segs = [{"fim": "f"}, {"fim": "h!"}, {"fim": "."}]
        corte_pausa.marcar(segs, [0, 1])
        self.assertEqual((segs[0]["jl"], segs[1]["jl"]), ("L", "J"))
        self.assertTrue(segs[0]["cola_depois"] and segs[1]["cola_antes"] and segs[2]["cola_antes"])


@exige_numpy
class AudioDoCorteJeL(unittest.TestCase):
    def _montar(self, jl, quieto=True):
        import numpy as np
        pd = _padrao()
        sr, spf = pd.quadro.amostragem, pd.quadro.amostragem // pd.quadro.fps
        mic = (np.sin(np.arange(sr * 4) / 7.0) * 800).astype("<i2")
        db = np.full(400, -80.0 if quieto else -10.0)
        P = SimpleNamespace(pd=pd, fontes={"f": SimpleNamespace(db=db, limiar=-40.0)})
        segs = [{"f": "f", "fonte": "f", "k": 0, "f0": 30, "n": 30, "jl": jl}, {"fonte": "f", "k": 0, "f0": 90, "n": 30}]
        partes = [np.ones(30 * spf, dtype=np.float32), np.full(30 * spf, 2.0, dtype=np.float32)]
        return P, segs, partes, {"f": mic}, spf, sr

    def test_corte_l_continua_o_silencio_do_original_sobre_a_cabeca_do_proximo_plano(self):
        import numpy as np
        from scripts.video.montar import corte_pausa
        P, segs, partes, mics, spf, sr = self._montar("L")
        self.assertEqual(corte_pausa.deslocar(P, segs, partes, mics), [0])
        d = int(P.pd.som.jl_desloca * sr)
        esperado = mics["f"][60 * spf:60 * spf + d - 1].astype(np.float32) / 32768
        self.assertTrue(np.allclose(partes[1][:len(esperado) // 2], esperado[:len(esperado) // 2]))
        self.assertTrue(np.allclose(partes[1][d:], 2.0))

    def test_corte_j_adianta_o_silencio_do_proximo_plano_sobre_a_cauda_do_anterior(self):
        import numpy as np
        from scripts.video.montar import corte_pausa
        P, segs, partes, mics, spf, sr = self._montar("J")
        self.assertEqual(corte_pausa.deslocar(P, segs, partes, mics), [0])
        d = int(P.pd.som.jl_desloca * sr)
        pre = mics["f"][90 * spf - d:90 * spf].astype(np.float32) / 32768
        self.assertTrue(np.allclose(partes[0][-d // 2:], pre[-d // 2:]))
        self.assertTrue(np.allclose(partes[0][:-d], 1.0))

    def test_mutante_sem_silencio_dos_dois_lados_nao_desloca_e_so_faz_rampa(self):
        from scripts.video.montar import corte_pausa
        P, segs, partes, mics, spf, sr = self._montar("L", quieto=False)
        self.assertEqual(corte_pausa.deslocar(P, segs, partes, mics), [])
        self.assertAlmostEqual(float(partes[0][-1]), 0.0, places=5)
        self.assertAlmostEqual(float(partes[1][0]), 0.0, places=5)


if __name__ == "__main__":
    unittest.main()
