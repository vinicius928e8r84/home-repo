import contextlib
import io
import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.parte_de_teste import fonte, medidas, nivel, palavra, parte, trecho


@exige_numpy
class PecasDoTrecho(unittest.TestCase):
    def _segs(self, ts=None, meds=None, fontes=None):
        from scripts.video.montar.plano import _pecas_do_trecho
        ts = ts or [trecho(0, inicio=1.0, fim=2.0), trecho(1)]
        meds = meds or [medidas(ts[0], ini_som=1.0, fim_som=1.9, som_antes=0.0, som_depois=5.0), medidas(ts[1])]
        P = parte(ts, meds, fontes)
        return _pecas_do_trecho(P, 0, ts[0]), P

    def test_uma_peca_simples_em_quadros_inteiros(self):
        segs, _ = self._segs()
        self.assertEqual(len(segs), 1)
        obtido = dict(segs[0])
        self.assertAlmostEqual(obtido.pop("pre"), 0.1)
        self.assertEqual(obtido, {"k": 0, "j": 0, "cena": 1, "fonte": "a", "f0": 27, "n": 35, "tela": "camera", "fim": ".", "rosto": None})

    def test_o_comeco_no_meio_do_quadro_marca_onde_o_som_entra(self):
        meds = [medidas(trecho(0), ini_som=1.02, fim_som=1.9, som_antes=0.0, som_depois=5.0), medidas(trecho(1))]
        segs, _ = self._segs(meds=meds)
        self.assertEqual(segs[0]["f0"], 27)
        self.assertAlmostEqual(segs[0]["a"], 0.92)

    def test_dois_pedacos_quando_a_pausa_e_cortada(self):
        ts = [trecho(0, inicio=1.0, fim=4.2, emenda="#"), trecho(1)]
        meds = [medidas(ts[0], ini_som=1.0, fim_som=4.0, som_antes=0.0, som_depois=8.0), medidas(ts[1])]
        segs, _ = self._segs(ts, meds, {"a": fonte(nivel(9.0, (1.0, 2.0), (3.0, 4.0)))})
        self.assertEqual([(s["j"], s["f0"], s["n"], s["fim"]) for s in segs], [(0, 27, 37, "h"), (1, 87, 42, "#")])
        self.assertEqual((segs[0]["jl"], segs[0]["cola_depois"], segs[1]["cola_antes"]), ("J", True, True))
        self.assertNotIn("jl", segs[1])
        self.assertNotIn("pre", segs[1])

    def test_folga_da_lista_perde_o_quadro_que_sobra(self):
        ts = [trecho(0, inicio=1.0, fim=2.0, folga=0.12), trecho(1)]
        meds = [medidas(ts[0], ini_som=1.0, fim_som=1.86, som_antes=0.0, som_depois=5.0), medidas(ts[1])]
        segs, _ = self._segs(ts, meds)
        self.assertEqual((segs[0]["f0"], segs[0]["n"]), (27, 32))
        self.assertAlmostEqual(segs[0]["fim_ajuste"][0] - segs[0]["fim_ajuste"][1], 1 / 30)

    def test_com_tom_de_sala_no_fim_nao_tira_quadro(self):
        ts = [trecho(0, inicio=1.0, fim=2.0, folga=0.12, cauda="0.25"), trecho(1)]
        meds = [medidas(ts[0], ini_som=1.0, fim_som=1.86, som_antes=0.0, som_depois=1.95), medidas(ts[1])]
        segs, _ = self._segs(ts, meds)
        self.assertNotIn("fim_ajuste", segs[0])
        self.assertAlmostEqual(segs[0]["tom"], 1.93)
        self.assertAlmostEqual(segs[0]["gravado"], 0.09)
        self.assertEqual(segs[0]["cauda"], 0.25)

    def _bordas(self, **mais):
        from scripts.video.montar.plano import _marcar_bordas
        v = {"a": 1.0, "b": 2.0, "b_fixo": False, "tom": None, "tom_antes": None, **mais}
        a, b, b_fixo, tom, tom_antes = (v[n] for n in ("a", "b", "b_fixo", "tom", "tom_antes"))
        segs = [{"f0": 30, "n": 30}]
        _marcar_bordas(segs, 1, ((a, 0.1, tom_antes), (b, b_fixo, tom), 30, None), {"ini_som": 1.2, "som_depois": 2.5, "fim_som": 1.9})
        return segs[0]

    def test_bordas_so_sao_marcadas_quando_o_quadro_nao_basta(self):
        self.assertEqual(self._bordas(a=1.0004), {"f0": 30, "n": 30, "pre": 0.1})
        self.assertEqual(self._bordas(a=1.0006)["a"], 1.0006)
        self.assertNotIn("b", self._bordas(b=1.9996, b_fixo=True))
        self.assertEqual(self._bordas(b=1.9994, b_fixo=True)["b"], 1.9994)
        self.assertNotIn("b", self._bordas(b=1.5))
        self.assertEqual(self._bordas(b=0.5, b_fixo=True)["b"], 1.03)
        self.assertNotIn("tom", self._bordas(tom=1.997))
        self.assertEqual(self._bordas(tom=1.995)["tom"], 1.995)
        self.assertEqual(self._bordas(tom=0.5)["tom"], 1.03)
        self.assertNotIn("cauda", self._bordas(tom=1.5))
        antes = self._bordas(tom_antes=1.05)
        self.assertEqual(antes["tom_antes"], 1.05)
        self.assertAlmostEqual(antes["gravado_antes"], 0.15)

    def test_recorte_por_dentro_vira_duas_pecas_com_tom_nas_duas_pontas(self):
        ws = [palavra("keep", 1.0, 1.4), palavra("drop", 1.5, 2.0), palavra("stay", 2.1, 2.9)]
        ts = [trecho(0, inicio=0.9, fim=3.2, cortar=[(1.45, 2.05)]), trecho(1)]
        meds = [medidas(ts[0], ini_som=1.0, fim_som=2.9, som_antes=0.0, som_depois=8.0), medidas(ts[1])]
        segs, P = self._segs(ts, meds, {"a": fonte(nivel(9.0, (1.0, 1.4), (1.5, 2.0), (2.1, 2.9)), ws)})
        self.assertEqual([s["fim"] for s in segs], ["r", "."])
        self.assertIn("tom", segs[0])
        self.assertIn("tom_antes", segs[1])
        self.assertNotIn("jl", segs[0])
        self.assertAlmostEqual(segs[1]["tom_antes"], 2.02 + P.pd.som.tom_de_sala.transicao)


@exige_numpy
class ZoomETempo(unittest.TestCase):
    def _zoom(self, pecas, telas=None):
        from scripts.video.montar.plano import _zoom_e_tempo
        segs = [{"k": k, "j": j, "n": round(d * 30), "fim": fim, "tela": tela, "rosto": rosto} for k, j, d, fim, tela, rosto in pecas]
        total = _zoom_e_tempo(parte([trecho(0)], telas=telas or {"camera": {}}), segs)
        return segs, total

    def _p(self, **mais):
        v = {"k": 0, "j": 1, "d": 4.0, "fim": "f", "tela": "camera", "rosto": None, **mais}
        return tuple(v[n] for n in ("k", "j", "d", "fim", "tela", "rosto"))

    def test_o_tempo_acumula_e_o_total_e_a_soma(self):
        segs, total = self._zoom([self._p(j=0, d=1.0), self._p(j=1, d=2.0), self._p(k=1, j=0, d=0.5)])
        self.assertEqual([s["t"] for s in segs], [0.0, 1.0, 3.0])
        self.assertEqual(total, 3.5)

    def test_o_zoom_troca_no_comeco_de_cada_trecho_menos_no_primeiro(self):
        segs, _ = self._zoom([self._p(j=0, fim="."), self._p(k=1, j=0, fim="."), self._p(k=2, j=0, fim=".")])
        self.assertEqual([s["zoom"] for s in segs], [1.0, 1.12, 1.0])

    def test_o_primeiro_pedaco_nunca_troca(self):
        segs, _ = self._zoom([self._p(j=1, fim="f!"), self._p(j=1)])
        self.assertEqual([s["zoom"] for s in segs], [1.0, 1.12])

    def test_dentro_do_trecho_so_troca_em_salto_ou_fim_de_frase_com_tempo_dos_dois_lados(self):
        def zoom_do_segundo(antes, desde, resto):
            segs, _ = self._zoom([self._p(j=0, d=desde, fim=antes), self._p(j=1, d=resto, fim=".")])
            return segs[1]["zoom"]
        self.assertEqual(zoom_do_segundo("h!", 0.5, 0.5), 1.12)
        self.assertEqual(zoom_do_segundo("f", 3.0, 1.8), 1.12)
        self.assertEqual(zoom_do_segundo("f", 2.9, 1.8), 1.0)
        self.assertEqual(zoom_do_segundo("f", 3.0, 1.7), 1.0)
        self.assertEqual(zoom_do_segundo("h", 4.0, 4.0), 1.0)

    def test_o_resto_soma_os_pedacos_seguintes_do_mesmo_trecho(self):
        segs, _ = self._zoom([self._p(j=0, d=4.0, fim="f"), self._p(j=1, d=1.0, fim="h"), self._p(j=2, d=1.0, fim=".")])
        self.assertEqual([s["zoom"] for s in segs], [1.0, 1.12, 1.12])
        segs, _ = self._zoom([self._p(j=0, d=4.0, fim="f"), self._p(j=1, d=1.0, fim="h"), self._p(k=1, j=0, d=5.0, fim=".")])
        self.assertEqual([s["zoom"] for s in segs], [1.0, 1.0, 1.12])

    def test_o_tempo_desde_a_troca_soma_os_pedacos(self):
        segs, _ = self._zoom([self._p(j=0, d=1.5, fim="h"), self._p(j=1, d=1.5, fim="f"), self._p(j=2, d=2.0, fim="f"), self._p(j=3, d=2.0, fim=".")])
        self.assertEqual([s["zoom"] for s in segs], [1.0, 1.0, 1.12, 1.12])

    def test_a_tela_manda_no_zoom_e_no_rosto(self):
        telas = {"camera": {}, "outra": {"zooms": [1.3, 1.4], "rosto": 1.7}}
        segs, _ = self._zoom([self._p(j=0, tela="outra"), self._p(k=1, j=0, tela="outra", rosto=True), self._p(k=2, j=0, rosto=True)], telas=telas)
        self.assertEqual([s["zoom"] for s in segs], [1.3, 1.7, 1.3])


@exige_numpy
class PlanoInteiro(unittest.TestCase):
    def _parte(self):
        ws = [palavra("one", 1.0, 1.9), palavra("two.", 3.0, 4.0), palavra("three", 6.0, 7.0)]
        ts = [trecho(0, inicio=1.0, fim=4.0, emenda="#"), trecho(1, inicio=6.0, fim=7.0, cena=2)]
        meds = [medidas(ts[0], som_antes=0.0, som_depois=6.0), medidas(ts[1], som_antes=4.0, som_depois=9.0)]
        db = nivel(10.0, (1.0, 1.9), (3.0, 4.0), (6.0, 7.0))
        return parte(ts, meds, {"a": fonte(db, ws)}, cenas={1: {"nome": "abertura"}, 2: {"nome": "fim"}})

    def test_o_plano_fica_guardado_e_a_fala_dele_nao_se_repete(self):
        from scripts.video.montar.plano import plano
        P = self._parte()
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            segs, total = plano(P, falar=True)
            self.assertIs(plano(P, falar=True), P._plano)
        self.assertEqual([(s["k"], s["j"]) for s in segs], [(0, 0), (0, 1), (1, 0)])
        self.assertAlmostEqual(total, sum(s["n"] for s in segs) / 30)
        linhas = saida.getvalue().splitlines()
        self.assertEqual(linhas[0], "2 trechos, 1 originais, 3 pecas; 00:04.30 antes de acelerar, 00:03.94 a 1.09x")
        self.assertEqual(linhas[1], "pausas encurtadas dentro das tomadas: 1 hesitacoes para 0.20 s e 0 fins de frase para 0.25 s")
        self.assertEqual(linhas[2:], ["  cena  1 abertura                     00:00.00  dura 00:02.32  1 tomadas",
                                      "  cena  2 fim                          00:02.32  dura 00:01.62  1 tomadas"])

    def test_sem_pedir_nao_fala_e_com_velocidades_diferentes_diz_outra_coisa(self):
        from scripts.video.montar.plano import plano
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            plano(self._parte())
        self.assertEqual(saida.getvalue(), "")
        P = self._parte()
        P.trechos[1]["velocidade"] = 1.2
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            plano(P, falar=True)
        self.assertIn("com a velocidade de cada trecho", saida.getvalue())

    def test_o_recorte_e_contado_na_descricao(self):
        from scripts.video.montar.plano import plano
        P = self._parte()
        P.fontes["a"] = fonte(nivel(10.0, (1.0, 1.4), (1.5, 2.0), (2.1, 4.0), (6.0, 7.0)), [palavra("keep", 1.0, 1.4), palavra("drop", 1.5, 2.0), palavra("stay", 2.1, 2.9)])
        P.trechos[0]["cortar"] = [(1.45, 2.05)]
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            plano(P, falar=True)
        self.assertIn("por dentro do take", saida.getvalue())

    def test_erro_no_motion_nao_deixa_plano_pela_metade(self):
        from scripts.video.montar.plano import plano
        P = self._parte()
        with mock.patch("scripts.video.montar.motion_plano.animar", side_effect=ValueError("x")):
            for _ in range(2):
                with self.assertRaises(ValueError):
                    plano(P)
        self.assertIsNone(P._plano)

    def test_as_palavras_no_tempo_do_corte(self):
        from scripts.video.montar.plano import palavras_no_corte, plano
        P = self._parte()
        segs, _ = plano(P)
        pal = palavras_no_corte(P)
        self.assertEqual([(w["w"], w["k"], w["cena"]) for w in pal], [("one", 0, 1), ("two.", 0, 1), ("three", 1, 2)])
        self.assertAlmostEqual(pal[0]["t"], 1.0 - segs[0]["f0"] / 30)


if __name__ == "__main__":
    unittest.main()
