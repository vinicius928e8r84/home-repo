import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao

RT = _padrao().ritmo


def _w(w, s, e):
    return {"w": w, "s": s, "e": e}


def _tomada(pausa=(2.0, 3.0), em_pausa=None, palavras=None):
    import numpy as np
    db = np.full(600, -15.0)
    db[int(pausa[0] * 100):int(pausa[1] * 100)] = -70.0
    for t0, t1, nivel in em_pausa or ():
        db[int(t0 * 100):int(t1 * 100)] = nivel
    f = SimpleNamespace(db=db, limiar=-44.0, video=None)
    P = SimpleNamespace(pd=_padrao(), fontes={"f": f}, palavras_do=lambda t: palavras)
    return P, f, {"fonte": "f"}


def _cortes(P, t, m=None):
    from scripts.video.montar import plano
    return plano._cortes_internos(P, t, m or {"fim_som": 5.9}, (0.0, 6.0))


@exige_numpy
class SilencioPeloNivel(unittest.TestCase):
    def test_o_silencio_comeca_onde_a_fala_acaba_no_nivel_e_nao_no_fim_da_palavra_do_whisper(self):
        from scripts.video.montar import corte_pausa
        P, f, _ = _tomada()
        f.db[190:200] = -38.0
        (qa, qb), = corte_pausa.silencios(f, (0.5, 5.5), RT)
        self.assertAlmostEqual(qa, 1.99, places=2)
        self.assertAlmostEqual(qb, 3.0, places=2)

    def test_mutante_nivel_de_silencio_e_a_mediana_da_fala_menos_25_db(self):
        from scripts.video.montar import corte_pausa
        P, f, _ = _tomada()
        f.db[180:200] = -34.0
        self.assertGreater(corte_pausa.silencios(f, (0.5, 5.5), RT)[0][0], 1.98)
        RT.silencio_abaixo_da_fala, antes = 15.0, RT.silencio_abaixo_da_fala
        try:
            self.assertLess(corte_pausa.silencios(f, (0.5, 5.5), RT)[0][0], 1.85)
        finally:
            RT.silencio_abaixo_da_fala = antes

    def test_pausa_mais_curta_que_a_pausa_longa_nao_e_silencio(self):
        from scripts.video.montar import corte_pausa
        P, f, _ = _tomada(pausa=(2.0, 2.2))
        self.assertEqual(corte_pausa.silencios(f, (0.5, 5.5), RT), [])


@exige_numpy
class JanelaDoCorte(unittest.TestCase):
    def test_a_janela_deixa_o_silencio_pedido_e_uma_folga_para_achar_o_rosto_parado(self):
        from scripts.video.montar import corte_pausa
        ini, fim = corte_pausa.janela((2.0, 3.0), RT, (0.11, 0.09))
        mexe = RT.folga_do_salto / 2
        self.assertAlmostEqual(ini, 2.11 - mexe, places=6)
        self.assertAlmostEqual(fim, 2.91 + mexe, places=6)

    def test_janela_menor_que_o_minimo_nao_corta(self):
        from scripts.video.montar import corte_pausa
        self.assertIsNone(corte_pausa.janela((2.0, 2.27), RT, (0.11, 0.09)))


@exige_numpy
class CorteNaPausa(unittest.TestCase):
    def test_fim_de_palavra_do_whisper_dentro_do_silencio_nao_cancela_o_corte(self):
        P, f, t = _tomada(palavras=[_w("one", 1.0, 2.5), _w("on", 3.0, 3.4)])
        (ini, fim, tipo), = _cortes(P, t)
        self.assertEqual(tipo, "h")
        self.assertAlmostEqual(fim - ini, 1.0 - RT.hesitacao_depois - RT.hesitacao_antes, places=2)
        self.assertTrue(ini < 2.5 < fim)

    def test_mutante_fala_baixa_dentro_do_silencio_cancela_o_corte(self):
        P, f, t = _tomada(em_pausa=[(2.4, 2.6, -44.0)], palavras=[_w("on", 2.4, 2.6)])
        self.assertEqual(_cortes(P, t), [])

    def test_mutante_corte_sobre_quadro_acima_de_47_db_nao_entra(self):
        P, f, t = _tomada(em_pausa=[(2.45, 2.46, -46.0)], palavras=[_w("a", 1.0, 2.0)])
        self.assertEqual(_cortes(P, t), [])
        P, f, t = _tomada(em_pausa=[(2.45, 2.46, -48.0)], palavras=[_w("a", 1.0, 2.0)])
        (ini, fim, _), = _cortes(P, t)
        self.assertLessEqual(float(f.db[int(ini * 100):int(fim * 100) + 1].max()), RT.corte_teto_db)

    def test_estalo_no_fim_da_pausa_sai_junto_com_o_corte(self):
        P, f, t = _tomada(pausa=(2.0, 3.4), palavras=[_w("loop.", 1.0, 1.9), _w("right", 3.4, 3.8)])
        f.db[329:340] = [-52, -29, -31, -38, -44, -49, -54, -58, -60, -61, -63]
        (ini, fim, tipo), = _cortes(P, t)
        self.assertEqual(tipo, "f")
        self.assertGreaterEqual(fim, 3.34 - 1e-6)
        self.assertLessEqual(float(f.db[int(round(fim * 100)):340].max()), RT.corte_teto_db)

    def test_fim_de_frase_fica_com_0_25_s_de_pausa(self):
        P, f, t = _tomada(palavras=[_w("okay.", 1.0, 1.9), _w("so", 3.0, 3.4)])
        (ini, fim, tipo), = _cortes(P, t)
        self.assertEqual(tipo, "f")
        self.assertAlmostEqual(1.0 - (fim - ini), 0.25, places=2)

    def test_mutante_depois_de_pergunta_a_pausa_fica_com_0_70_s(self):
        P, f, t = _tomada(pausa=(2.0, 3.4), palavras=[_w("okay?", 1.0, 1.9), _w("so", 3.4, 3.8)])
        (ini, fim, tipo), = _cortes(P, t)
        self.assertEqual(tipo, "f")
        self.assertAlmostEqual(1.4 - (fim - ini), 0.70, places=2)

    def test_hesitacao_no_meio_da_frase_fica_com_a_pausa_curta_do_padrao(self):
        P, f, t = _tomada(palavras=[_w("so", 1.0, 1.9), _w("um", 3.0, 3.4)])
        (ini, fim, tipo), = _cortes(P, t)
        self.assertEqual(tipo, "h")
        self.assertAlmostEqual(1.0 - (fim - ini), 0.20, places=2)


@exige_numpy
class RostoParado(unittest.TestCase):
    def _db(self):
        import numpy as np
        return np.full(600, -70.0)

    def test_escolhe_o_par_de_quadros_mais_parecido_sem_mudar_o_tamanho_do_corte(self):
        from scripts.video.montar import corte_pausa
        jan = (1.0, 2.0)
        ini, salto = corte_pausa.escolher(jan, lambda a, b: abs(a - 1.06), RT, self._db())
        self.assertAlmostEqual(ini, 1.06, places=2)
        self.assertAlmostEqual(salto, 0.0, places=2)

    def test_mutante_sem_medida_do_rosto_fica_no_meio_da_janela(self):
        from scripts.video.montar import corte_pausa
        ini, salto = corte_pausa.escolher((1.0, 2.0), None, RT, self._db())
        self.assertAlmostEqual(ini, 1.0 + RT.folga_do_salto / 2, places=6)
        self.assertIsNone(salto)

    def test_posicao_com_quadro_acima_do_teto_nao_entra(self):
        from scripts.video.montar import corte_pausa
        db = self._db()
        db[106] = -30.0
        ini, _ = corte_pausa.escolher((1.0, 2.0), lambda a, b: abs(a - 1.06), RT, db)
        self.assertGreater(ini, 1.06)
        db[:] = -30.0
        self.assertIsNone(corte_pausa.escolher((1.0, 2.0), None, RT, db))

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
        c = int(P.pd.som.jl_fusao * sr)
        self.assertAlmostEqual(float(partes[1][d - 1]), 2.0, places=2)
        self.assertGreater(float(partes[1][d - c // 4]), 1.0)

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
