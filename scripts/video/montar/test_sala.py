import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_portadas import _padrao

SR = 48000


def _nivel(x):
    import numpy as np
    return float(10 * np.log10(float(np.mean(x.astype(np.float64) ** 2)) + 1e-12))


def _maior_mudo(x):
    import numpy as np
    d = np.diff(np.concatenate([[0], (x == 0).astype(np.int8), [0]]))
    corridas = np.flatnonzero(d == -1) - np.flatnonzero(d == 1)
    return int(corridas.max()) if len(corridas) else 0


@exige_numpy
class TomDeSalaDeVerdade(unittest.TestCase):
    def _take(self, sala=(12.0, 12.6), fala=((0.0, 5.0),), **trocas):
        import numpy as np
        rng = np.random.default_rng(3)
        mic = np.zeros(20 * SR, dtype=np.int16)
        db = np.full(2000, -120.0, dtype=np.float32)
        for a, b in fala:
            i, j = round(a * SR), round(b * SR)
            mic[i:j] = (8000 * np.sin(2 * np.pi * 300 * np.arange(j - i) / SR)).astype(np.int16)
            db[round(a * 100):round(b * 100)] = -15.0
        if sala:
            i, j = round(sala[0] * SR), round(sala[1] * SR)
            mic[i:j] = rng.normal(0, 6, j - i).round().astype(np.int16)
            db[round(sala[0] * 100):round(sala[1] * 100)] = -75.0
        fonte = SimpleNamespace(db=db, limiar=-40.0, nome="a")
        return SimpleNamespace(pd=_padrao(**trocas), fontes={"a": fonte}), fonte, mic

    def test_mutante_o_tom_de_sala_nunca_e_copiado_do_silencio_digital(self):
        import numpy as np
        from scripts.video.montar.sala import tom_de_sala
        from scripts.video.montar.som import _peca_de_voz
        P, fonte, mic = self._take()
        tom = tom_de_sala(P, fonte, mic, (5.5, int(0.3 * SR)))
        self.assertEqual(_maior_mudo(tom), _maior_mudo(np.array(mic[int(12.1 * SR):int(12.5 * SR)])))
        self.assertAlmostEqual(_nivel(tom), 20 * np.log10(6 / 32768), delta=1.5)
        peca = {"fonte": "a", "f0": 135, "n": 30, "tom": 5.0, "k": 0}
        x = _peca_de_voz(P, peca, mic)
        self.assertEqual(len(x), SR)
        self.assertGreater(_nivel(x[SR // 2:]), -80.0)
        self.assertLess(_maior_mudo(x), int(0.01 * SR))

    def test_mutante_buraco_de_silencio_digital_no_meio_da_peca_recebe_tom_real(self):
        from scripts.video.montar.som import _peca_de_voz
        P, fonte, mic = self._take(fala=((0.0, 5.0), (5.4, 8.0)))
        peca = {"fonte": "a", "f0": 120, "n": 90, "k": 0}
        bruto = mic[4 * SR:7 * SR].astype("float32") / 32768
        self.assertGreaterEqual(_maior_mudo(bruto), int(0.39 * SR))
        x = _peca_de_voz(P, peca, mic)
        self.assertLess(_maior_mudo(x), int(0.01 * SR))
        self.assertAlmostEqual(_nivel(x[int(1.1 * SR):int(1.3 * SR)]), -74.7, delta=1.5)
        self.assertEqual(x[SR // 10:SR].tolist(), bruto[SR // 10:SR].tolist())
        self.assertEqual(x[int(1.5 * SR):-SR // 10].tolist(), bruto[int(1.5 * SR):-SR // 10].tolist())

    def test_buraco_menor_que_o_minimo_fica_como_gravado(self):
        from scripts.video.montar.sala import buracos
        import numpy as np
        x = np.ones(SR, dtype=np.float32)
        x[1000:1000 + int(0.009 * SR)] = 0.0
        x[20000:20000 + int(0.02 * SR)] = 0.0
        self.assertEqual(buracos(x, _padrao().som.tom_de_sala, SR), [(20000, 20000 + int(0.02 * SR))])

    def test_sala_curta_demais_vira_laco_sem_degrau_e_sem_zeros(self):
        import numpy as np
        from scripts.video.montar.sala import tom_de_sala
        P, fonte, mic = self._take(sala=(12.0, 12.3))
        tom = tom_de_sala(P, fonte, mic, (5.5, int(0.6 * SR)))
        self.assertEqual(len(tom), int(0.6 * SR))
        self.assertLess(_maior_mudo(tom), 60)
        self.assertAlmostEqual(_nivel(tom), 20 * np.log10(6 / 32768), delta=2.0)
        self.assertLess(float(np.abs(np.diff(tom)).max()), 60 / 32768)

    def test_mutante_take_sem_sala_real_recebe_tom_sintetico_baixo_com_o_espectro_do_take(self):
        import numpy as np
        from scripts.video.montar.sala import tom_de_sala
        P, fonte, mic = self._take(sala=None)
        tom = tom_de_sala(P, fonte, mic, (5.5, int(0.5 * SR)))
        self.assertEqual(len(tom), int(0.5 * SR))
        self.assertAlmostEqual(_nivel(tom), P.pd.som.tom_de_sala.sintetico, delta=0.1)
        self.assertEqual(_maior_mudo(tom), 0)
        espectro = np.abs(np.fft.rfft(tom))
        self.assertAlmostEqual(float(np.argmax(espectro)) * SR / len(tom), 300.0, delta=30.0)
        self.assertEqual(tom.tolist(), tom_de_sala(P, fonte, mic, (5.5, int(0.5 * SR))).tolist())

    def test_mutante_respiracao_acima_da_sala_nao_serve_de_tom(self):
        from scripts.video.montar.sala import teto_da_sala, tom_de_sala
        P, fonte, mic = self._take()
        fonte.db[660:700] = -50.0
        mic[round(6.6 * SR):7 * SR] = 300
        self.assertAlmostEqual(teto_da_sala(fonte.db, fonte.limiar, P.pd.som.tom_de_sala), -69.0, delta=0.01)
        tom = tom_de_sala(P, fonte, mic, (6.8, int(0.2 * SR)))
        self.assertAlmostEqual(_nivel(tom), -74.7, delta=1.5)

    def test_cauda_do_trecho_alonga_a_rampa_para_o_tom(self):
        from scripts.video.montar.emenda import borda_do_tom
        P, _, _ = self._take()
        peca = {"f0": 0, "tom": 0.5}
        self.assertEqual(borda_do_tom(P, peca, SR), (SR // 2, int(0.015 * SR)))
        self.assertEqual(borda_do_tom(P, {**peca, "cauda": 0.08}, SR), (SR // 2, int(0.08 * SR)))


    def test_mutante_comeco_sem_silencio_leva_tom_de_sala_ate_a_primeira_palavra(self):
        import numpy as np
        from scripts.video.montar.som import _peca_de_voz
        P, _, mic = self._take(fala=((0.0, 5.0), (5.0, 8.0)))
        peca = {"fonte": "a", "f0": 150, "n": 30, "tom_antes": 5.15, "a": 5.0, "k": 0}
        x = _peca_de_voz(P, peca, mic)
        antes, depois = x[SR // 50:int(0.13 * SR)], x[int(0.16 * SR):-SR // 20]
        self.assertAlmostEqual(_nivel(antes * 32768), 20 * np.log10(6), delta=1.5)
        self.assertLess(_maior_mudo(antes), 20)
        self.assertTrue(np.allclose(depois * 32768, mic[int(5.16 * SR):6 * SR - SR // 20], atol=1.0))
        self.assertGreater(_nivel(x[int(0.14 * SR):int(0.15 * SR)] * 32768), 40.0)

    def test_mutante_peca_partida_so_na_imagem_nao_corta_a_fala(self):
        import numpy as np
        from unittest import mock
        from scripts.video.montar import som
        P, _, mic = self._take(fala=((0.0, 8.0),))
        pecas = [{"fonte": "a", "k": 0, "f0": 30, "n": 30, "a": 1.0}, {"fonte": "a", "k": 0, "f0": 60, "n": 30, "a": 1.995},
                 {"fonte": "a", "k": 0, "f0": 150, "n": 30}, {"fonte": "a", "k": 1, "f0": 180, "n": 30}]
        with mock.patch.object(som, "_microfones", return_value={"a": mic}):
            partes, _ = som._cortar_o_microfone(P, pecas)
        junta = np.concatenate(partes[:2])[SR - 2000:SR + 2000] * 32768
        self.assertTrue(np.allclose(junta, mic[2 * SR - 2000:2 * SR + 2000], atol=1.0))
        self.assertLess(abs(float(partes[1][-1])), 1e-3)
        self.assertLess(abs(float(partes[2][5])), 0.01)
        self.assertLess(abs(float(partes[2][-5])), 0.01)
        self.assertLess(abs(float(partes[3][5])), 0.01)
        self.assertEqual(som.coladas(pecas, 30), [(False, True), (True, False), (False, False), (False, False)])
        cortada = [{**pecas[0], "b": 1.9}, pecas[1]]
        self.assertEqual(som.coladas(cortada, 30), [(False, False), (False, False)])
        self.assertEqual(som.coladas([pecas[0], {**pecas[1], "tom_antes": 2.1}], 30), [(False, False), (False, False)])
        self.assertEqual(som.coladas([{**pecas[0], "tom": 1.9}, pecas[1]], 30), [(False, False), (False, False)])


if __name__ == "__main__":
    unittest.main()
