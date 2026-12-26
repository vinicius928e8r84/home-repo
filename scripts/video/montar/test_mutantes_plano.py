import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.parte_de_teste import fonte, medidas, nivel, palavra, parte, trecho


def _perto(caso, obtido, esperado, casas=6):
    caso.assertEqual(len(obtido), len(esperado), obtido)
    for a, b in zip(obtido, esperado):
        if isinstance(b, float):
            caso.assertAlmostEqual(a, b, casas, obtido)
        else:
            caso.assertEqual(a, b, obtido)


@exige_numpy
class Quietos(unittest.TestCase):
    def test_o_limiar_e_estrito_e_o_minimo_e_inclusivo(self):
        import numpy as np

        from scripts.video.montar.plano import quietos
        db = np.array([-40.0] * 30 + [-50.0] * 30 + [-20.0] * 40, dtype=np.float32)
        self.assertEqual(quietos(db, -40.0, (0.0, 1.0), 0.3), [(0.3, 0.6)])
        self.assertEqual(quietos(db, -40.0, (0.0, 1.0), 0.31), [])

    def test_a_janela_fora_do_som_e_cortada_nas_pontas(self):
        from scripts.video.montar.plano import quietos
        db = nivel(2.0, (0.5, 1.5))
        self.assertEqual(quietos(db, -40.0, (-1.0, 5.0), 0.2), [(0.0, 0.5), (1.5, 2.0)])
        self.assertEqual(quietos(db, -40.0, (0.2, 1.8), 0.2), [(0.2, 0.5), (1.5, 1.8)])

    def test_o_silencio_logo_depois_de_outro_nao_se_perde(self):
        from scripts.video.montar.plano import quietos
        db = nivel(1.0, (0.3, 0.31), (0.6, 0.61))
        self.assertEqual(quietos(db, -40.0, (0.0, 1.0), 0.01), [(0.0, 0.3), (0.31, 0.6), (0.61, 1.0)])


@exige_numpy
class Bordas(unittest.TestCase):
    def test_emenda_solta_pede_virgula_borda_livre_fala_solta_e_fim_depois_do_som(self):
        from scripts.video.montar.plano import emenda_solta

        def solta(colada=False, **mais):
            t = trecho(0, **{"emenda": ",", "fim": 2.0, **mais})
            return emenda_solta(parte([t], [medidas(t, fim_som=2.02, colada=colada)]), t)
        self.assertTrue(solta())
        self.assertFalse(solta(fim=1.999))
        self.assertFalse(solta(emenda="."))
        self.assertFalse(solta(fixa=True))
        self.assertFalse(solta(colada=True))

    def _comeco(self, anterior=None, fim_som_anterior=2.0, t=None, **med):
        from scripts.video.montar.plano import _comeco
        ant = trecho(0, **(anterior or {}))
        t = trecho(1, **{"inicio": 5.0, "fim": 6.0, **(t or {})})
        ts = [ant, t]
        ms = [medidas(ant, fim_som=fim_som_anterior), medidas(t, **{"ini_som": 5.5, "som_antes": 4.0, **med})]
        return _comeco(parte(ts, ms), 1, ts[1])

    def test_o_primeiro_trecho_nao_olha_o_ultimo(self):
        from scripts.video.montar.plano import _comeco
        t = [trecho(0), trecho(1, emenda=",", fim=9.0)]
        ms = [medidas(t[0]), medidas(t[1])]
        _perto(self, _comeco(parte(t, ms), 0, t[0]), (0.9, 0.1, None))

    def test_depois_de_emenda_solta_vale_a_maior_espera(self):
        solta = {"emenda": ",", "fim": 2.0}
        _perto(self, self._comeco(anterior=solta, t={"antes": 0.04}), (5.4, 0.1, None))
        _perto(self, self._comeco(anterior=solta, t={"antes": 0.3}), (5.2, 0.3, None))
        _perto(self, self._comeco(anterior={"emenda": "."}, t={"antes": 0.04}), (5.46, 0.04, None))
        _perto(self, self._comeco(anterior={"emenda": ",", "fixa": True}), (5.0, None, None))

    def test_o_som_anterior_limita_o_comeco_e_o_resto_vira_tom(self):
        _perto(self, self._comeco(som_antes=5.45), (5.4, 0.1, 5.47))
        _perto(self, self._comeco(som_antes=5.384), (5.404, 0.096, None))
        _perto(self, self._comeco(som_antes=5.49), (5.4, 0.1, 5.5))

    def test_inicio_fixo_segura_o_comeco_no_inicio_da_lista(self):
        _perto(self, self._comeco(ini_fixo=True, t={"inicio": 5.45}), (5.4, 0.1, 5.45))
        _perto(self, self._comeco(ini_fixo=True, t={"inicio": 5.8}), (5.4, 0.1, 5.5))
        _perto(self, self._comeco(ini_fixo=False, t={"inicio": 5.45}), (5.4, 0.1, None))

    def test_comeco_do_arquivo_nao_fica_negativo(self):
        _perto(self, self._comeco(ini_som=0.05, som_antes=0.0), (0.0, 0.1, 0.02))

    def test_espera_depois_do_fim_por_lugar_do_trecho(self):
        from scripts.video.montar.plano import _extra_do_fim
        ts = [trecho(0, emenda="#"), trecho(1), trecho(2, emenda="#"), trecho(3, fim_extra=0.0)]
        P = parte(ts)
        P.pd.ritmo.fim_de_cena, P.pd.ritmo.fim_do_video = 0.2, 0.7
        self.assertEqual([_extra_do_fim(P, k, ts[k]) for k in range(4)], [0.2, 0.0, 0.2, 0.0])
        self.assertEqual(_extra_do_fim(P, 3, {**ts[3], "fim_extra": None}), 0.7)

    def test_o_piso_da_folga_cai_quando_a_lista_pede(self):
        from scripts.video.montar.plano import piso_da_folga
        P = parte([trecho(0)])
        self.assertEqual(piso_da_folga(P, trecho(0)), 0.15)
        self.assertEqual(piso_da_folga(P, trecho(0, folga=0.5)), 0.08)

    def _a_menos(self, fu, n=100, **mais):
        from scripts.video.montar.plano import _quadro_a_menos
        ts = [trecho(0, **mais), trecho(1)]
        P = parte(ts, [medidas(ts[0], fim_som=10.0), medidas(ts[1])])
        f0 = round((10.0 + fu) * 30) - n
        return _quadro_a_menos(P, 0, ts[0], {"f0": f0, "n": n})

    def test_o_quadro_a_menos_so_com_folga_da_lista_e_sobra_de_mais_de_5_ms(self):
        _perto(self, self._a_menos(5 / 30, folga=0.12), (5 / 30, 4 / 30))
        self.assertIsNone(self._a_menos(5 / 30))
        self.assertIsNone(self._a_menos(5 / 30, folga=0.17))
        self.assertIsNone(self._a_menos(4 / 30, folga=4 / 30 - 0.004))
        self.assertIsNotNone(self._a_menos(4 / 30, folga=4 / 30 - 0.006))
        _perto(self, self._a_menos(5 / 30, n=2, folga=0.12), (5 / 30, 4 / 30))
        self.assertIsNone(self._a_menos(5 / 30, n=1, folga=0.12))
        self.assertIsNone(self._a_menos(5 / 30, folga=0.12, fim_extra=0.1))
        self.assertIsNone(self._a_menos(3 / 30, folga=0.08))
        _perto(self, self._a_menos(4 / 30, folga=0.08), (4 / 30, 3 / 30))

    def _fim(self, t=None, **med):
        from scripts.video.montar.plano import _fim
        ts = [trecho(0, **{"fim": 2.0, **(t or {})}), trecho(1)]
        return _fim(parte(ts, [medidas(ts[0], **{"fim_som": 1.8, "som_depois": 9.0, **med}), medidas(ts[1])]), 0, ts[0])

    def test_borda_da_lista_quando_nao_ha_onde_por_folga(self):
        for t, med in (({"emenda": ",", "fim": 1.5}, {}), ({"fixa": True}, {}), ({}, {"colada": True})):
            self.assertEqual(self._fim(t, **med), (t.get("fim", 2.0), True, None))

    def test_folga_depois_do_som_e_tom_quando_o_som_seguinte_esta_perto(self):
        _perto(self, self._fim(), (1.95, False, None))
        _perto(self, self._fim({"emenda": ",", "fim": 1.79}), (1.95, False, None))
        _perto(self, self._fim(som_depois=1.95 + 1 / 30 + 0.02 + 1e-6), (1.95, False, None))
        _perto(self, self._fim(som_depois=2.0), (1.95, False, 1.98))
        _perto(self, self._fim(som_depois=1.81), (1.95, False, 1.82))


@exige_numpy
class CortesNaPausa(unittest.TestCase):
    def _cortes(self, *palavras, janela=(1.0, 5.0), fim_som=4.0, falas=((1.0, 2.0), (3.0, 4.0))):
        from scripts.video.montar.plano import _cortes_internos
        t = trecho(0, inicio=janela[0], fim=janela[1])
        f = fonte(nivel(8.0, *falas), [palavra(*p) for p in palavras])
        P = parte([t], [medidas(t, fim_som=fim_som)], {"a": f})
        return _cortes_internos(P, t, P.medida(t), janela)

    def _um(self, obtido, ini, fim, tipo):
        self.assertEqual(len(obtido), 1, obtido)
        _perto(self, obtido[0], (ini, fim, tipo), 2)

    def test_hesitacao_fim_de_frase_e_pergunta_deixam_folgas_diferentes(self):
        outra = ("then", 3.0, 3.9)
        self._um(self._cortes(("well", 1.1, 1.9), outra), 2.11, 2.91, "h")
        self._um(self._cortes(("done.", 1.1, 1.9), outra), 2.15, 2.90, "f")
        self._um(self._cortes(("done?\")", 1.1, 1.9), outra), 2.50, 2.80, "f")
        self._um(self._cortes(("why?", 1.1, 1.9), outra), 2.50, 2.80, "f")
        self._um(self._cortes(), 2.11, 2.91, "h")

    def test_a_palavra_antes_da_pausa_e_a_ultima_que_comecou_antes_dela(self):
        self._um(self._cortes(("ok.", 1.1, 1.4), ("and", 2.03, 2.1)), 2.11, 2.91, "h")
        self._um(self._cortes(("and", 1.1, 1.4), ("ok.", 2.06, 2.1)), 2.11, 2.91, "h")

    def test_a_busca_vai_do_comeco_ate_o_fim_do_som_dentro_da_janela(self):
        falas = ((1.0, 2.0), (3.0, 4.0), (5.0, 6.0))
        self.assertEqual(len(self._cortes(janela=(1.0, 8.0), fim_som=6.0, falas=falas)), 2)
        self.assertEqual(len(self._cortes(janela=(1.0, 4.2), fim_som=6.0, falas=falas)), 1)
        self.assertEqual(len(self._cortes(janela=(1.0, 8.0), fim_som=4.0, falas=falas)), 1)

    def test_pausa_que_o_corte_nao_aproveita_fica(self):
        self.assertEqual(self._cortes(falas=((1.0, 2.0), (2.25, 4.0))), [])

    def test_salto_visivel_marca_o_corte(self):
        with mock.patch("scripts.video.montar.plano.rosto.salto_de", return_value=lambda a, b: 9.0):
            self.assertEqual([c[2] for c in self._cortes()], ["h!"])
        with mock.patch("scripts.video.montar.plano.rosto.salto_de", return_value=lambda a, b: 1.0):
            self.assertEqual([c[2] for c in self._cortes()], ["h"])


if __name__ == "__main__":
    unittest.main()
