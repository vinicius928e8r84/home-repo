import unittest

from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class Pecas(unittest.TestCase):
    def test_quietos_acha_os_silencios_com_o_minimo(self):
        import numpy as np

        from scripts.video.montar.plano import quietos
        db = np.array([-20.0] * 100 + [-60.0] * 40 + [-20.0] * 50 + [-60.0] * 10 + [-20.0] * 20, dtype=np.float32)
        self.assertEqual(quietos(db, -40.0, (0.0, 2.2), 0.3), [(1.0, 1.4)])
        self.assertEqual(len(quietos(db, -40.0, (0.0, 2.2), 0.05)), 2)

    def _parte(self, trechos, medidas):
        from types import SimpleNamespace

        from scripts.video.montar import padrao
        return SimpleNamespace(pd=padrao.carregar(), trechos=trechos, medida=lambda t: medidas[t["i"]])

    def _trecho(self, i, **mais):
        base = {"i": i, "emenda": ".", "fixa": False, "inicio": 10.0, "fim": 12.0, "antes": 0.15}
        return {**base, **mais}

    def test_comeco_tem_o_pre_antes_da_primeira_palavra(self):
        from scripts.video.montar.plano import _comeco
        m = {"ini_som": 10.5, "som_antes": 9.0, "ini_fixo": False}
        P = self._parte([self._trecho(0)], [m])
        a, pre, tom = _comeco(P, 0, P.trechos[0])
        self.assertAlmostEqual(a, 10.35)
        self.assertAlmostEqual(pre, 0.15)
        self.assertIsNone(tom)

    def test_mutante_comeco_sem_silencio_na_gravacao_ganha_o_pre_com_tom_de_sala(self):
        from types import SimpleNamespace

        import numpy as np

        from scripts.video.montar.plano import _comeco, _pecas_do_trecho
        m = {"ini_som": 10.5, "som_antes": 10.42, "ini_fixo": False, "fim_som": 11.5, "som_depois": 13.0, "colada": False}
        P = self._parte([self._trecho(0, cena=1, fonte="a", tela="mapa")], [m])
        a, pre, tom = _comeco(P, 0, P.trechos[0])
        self.assertAlmostEqual(a, 10.35)
        self.assertAlmostEqual(pre, 0.15)
        self.assertAlmostEqual(tom, 10.44)
        P.pd.quadro.fps = 30
        P.fontes = {"a": SimpleNamespace(db=np.full(2000, -20.0), limiar=-40.0)}
        P.palavras_do = lambda t: []
        ini = _pecas_do_trecho(P, 0, P.trechos[0])[0]
        self.assertAlmostEqual(ini["tom_antes"], 10.44)
        self.assertAlmostEqual(ini["gravado_antes"], 0.06)
        self.assertAlmostEqual(ini["pre"], 0.15)
        self.assertLessEqual(ini["f0"] / 30, 10.35)

    def test_emenda_firme_continua_na_borda_da_lista(self):
        from scripts.video.montar.plano import _comeco, emenda_solta
        ms = [{"ini_som": 10.5, "fim_som": 11.0, "colada": False}, {"ini_som": 10.5, "som_antes": 9.0, "ini_fixo": False}]
        P = self._parte([self._trecho(0, emenda=",", fim=10.9), self._trecho(1)], ms)
        self.assertFalse(emenda_solta(P, P.trechos[0]))
        self.assertEqual(_comeco(P, 1, P.trechos[1]), (10.0, None, None))

    def test_fim_com_folga_e_tom_de_sala_quando_o_som_vem_logo(self):
        from scripts.video.montar.plano import _fim
        m = {"fim_som": 11.0, "som_depois": 11.2, "colada": False}
        P = self._parte([self._trecho(0), self._trecho(1)], [m, m])
        b, fixo, tom = _fim(P, 0, P.trechos[0])
        self.assertAlmostEqual(b, 11.15)
        self.assertFalse(fixo)
        self.assertAlmostEqual(tom, 11.18)

    def test_folga_do_trecho_vale_no_lugar_da_folga_do_padrao(self):
        from scripts.video.montar.plano import _fim
        m = {"fim_som": 11.0, "som_depois": 13.0, "colada": False}
        P = self._parte([self._trecho(0, folga=0.08), self._trecho(1)], [m, m])
        self.assertAlmostEqual(_fim(P, 0, P.trechos[0])[0], 11.08)
        self.assertAlmostEqual(_fim(P, 1, P.trechos[1])[0], 11.0 + P.pd.ritmo.folga + P.pd.ritmo.fim_do_video)

    def test_folga_do_trecho_chega_do_json_ate_o_trecho_da_parte(self):
        from types import SimpleNamespace

        from scripts.video.montar.parte import Parte
        eu = SimpleNamespace(fonte=lambda a: SimpleNamespace(nome="f"), telas={"mapa": {}}, pd=SimpleNamespace(ritmo=SimpleNamespace(pre=0.1)), _velocidade=lambda i, t: 1.0, _rosto=lambda i, t: None)
        base = {"arquivo": "a.mp4", "cena": 1, "inicio": 1.0, "fim": 2.0, "tela": "mapa"}
        self.assertEqual(Parte._trecho(eu, 0, dict(base, folga=0.08), None)["folga"], 0.08)
        self.assertIsNone(Parte._trecho(eu, 0, base, None)["folga"])

    def test_fim_com_gravacao_suficiente_nao_pede_tom(self):
        from scripts.video.montar.plano import _fim
        m = {"fim_som": 11.0, "som_depois": 13.0, "colada": False}
        P = self._parte([self._trecho(0), self._trecho(1)], [m, m])
        self.assertEqual(_fim(P, 0, P.trechos[0])[2], None)

    def test_medida_ignora_estalo_solto_depois_da_fala(self):
        import numpy as np

        from scripts.video.montar.medida import fim_da_fala
        db = np.full(600, -60.0, dtype=np.float32)
        db[100:300] = -20.0
        db[320] = -20.0
        db[400:500] = -20.0
        t = {"fala_fim": None, "fim": 3.0}
        fim, depois, colada = fim_da_fala(db, -40.0, t, [{"s": 1.0, "e": 2.9}])
        self.assertEqual((fim, depois, colada), (3.0, 4.0, False))

    def test_particao_da_legenda_respeita_o_teto(self):
        from scripts.video.montar import padrao
        from scripts.video.montar.legenda import partir
        from scripts.video.montar.legenda_largura import largura
        ws = [{"w": w, "t": i * 0.3, "e": i * 0.3 + 0.2} for i, w in enumerate("the quick brown fox jumps over the lazy dog again".split())]
        pd = padrao.carregar()
        blocos = partir(ws, lambda w: 400, pd)
        self.assertGreater(len(blocos), 1)
        self.assertEqual([w for b in blocos for w in b], ws)
        self.assertTrue(all(largura(" ".join(w["w"] for w in b), pd.legenda) <= 400 for b in blocos))

    def test_partir_nao_divide_o_que_cabe(self):
        from scripts.video.montar import padrao
        from scripts.video.montar.legenda import partir
        ws = [{"w": "hello", "t": 0.0, "e": 0.3}, {"w": "world", "t": 0.4, "e": 0.7}]
        self.assertEqual(partir(ws, lambda w: 1800, padrao.carregar()), [ws])

    def test_tempo_do_ass(self):
        from scripts.video.montar.ass import ass_t
        self.assertEqual(ass_t(0), "0:00:00.00")
        self.assertEqual(ass_t(3725.5), "1:02:05.50")
        self.assertEqual(ass_t(-1), "0:00:00.00")

    def test_inicio_e_fim_das_cenas(self):
        from scripts.video.montar.tempo import fim_das_cenas, inicio_das_cenas
        segs = [{"cena": 1, "t": 0, "n": 30}, {"cena": 1, "t": 1.0, "n": 30}, {"cena": 2, "t": 2.0, "n": 15}]
        self.assertEqual(inicio_das_cenas(segs), {1: 0, 2: 2.0})
        self.assertEqual(fim_das_cenas(segs, 30), {1: 2.0, 2: 2.5})

    def test_elemento_oculto_ou_apagado(self):
        from scripts.video.montar.tempo import alfa_do_elemento
        self.assertEqual(alfa_do_elemento({}, 0.22), 1.0)
        self.assertAlmostEqual(alfa_do_elemento({"antes": "apagado"}, 0.22), 0.78)


if __name__ == "__main__":
    unittest.main()
