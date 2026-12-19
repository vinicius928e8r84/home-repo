import io
import unittest
from contextlib import ExitStack, redirect_stdout
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

SR = 48000


def maior_digital(x):
    q = x[:len(x) // 480 * 480].reshape(-1, 480)
    mudo = (10 * np.log10((q ** 2).mean(axis=1) + 1e-12) <= -100.0).astype(np.int8)
    corridas = np.flatnonzero(np.diff(np.concatenate([[0], mudo, [0]])) == -1) - np.flatnonzero(np.diff(np.concatenate([[0], mudo, [0]])) == 1)
    return int(corridas.max()) * 480 if len(corridas) else 0


def _pd():
    from scripts.video.montar import padrao
    return padrao.carregar()


def _trecho(**mais):
    return {"i": 0, "inicio": 10.0, "fim": 20.0, "cena": 1, "fonte": "a", **mais}


def _fonte(db, palavras):
    return SimpleNamespace(db=db, limiar=-40.0, nome="a", palavras=palavras)


def _palavras():
    ws = [("one", 10.2, 10.6), ("is", 11.0, 11.3), ("that", 11.3, 11.6), ("two", 12.0, 12.4)]
    return [{"s": s, "e": e, "w": w} for w, s, e in ws]


def _quietos(db, lim, janela, minimo):
    from scripts.video.montar.plano import quietos
    return quietos(db, lim, janela, minimo)


@exige_numpy
class RecorteInternoNoPlano(unittest.TestCase):
    def _P(self, db):
        return SimpleNamespace(pd=_pd(), fontes={"a": _fonte(db, _palavras())})

    def _cortes(self, db, corte):
        from scripts.video.montar import recorte_interno
        t = _trecho(cortar=recorte_interno.ler(0, _trecho(cortar=[corte])))
        return recorte_interno.cortes(self._P(db), t, (9.9, 20.1), _quietos)

    def test_ler_exige_pares_por_dentro_do_trecho_e_em_ordem(self):
        from scripts.video.montar import recorte_interno
        from scripts.video.montar.base import ErroDeMontagem
        self.assertEqual(recorte_interno.ler(0, _trecho(cortar=[[11.0, 11.6]])), [(11.0, 11.6)])
        self.assertEqual(recorte_interno.ler(0, _trecho()), [])
        for ruim in ([[9.0, 11.0]], [[11.0, 21.0]], [[11.6, 11.0]], [[11.0, 11.6], [11.5, 12.0]], [11.0], "x"):
            with self.assertRaises(ErroDeMontagem):
                recorte_interno.ler(0, _trecho(cortar=ruim))

    def test_fala_sem_pausa_usa_a_borda_da_palavra_e_completa_cauda_e_cabeca_com_tom(self):
        c = self._cortes(np.full(3000, -10.0, dtype=np.float32), (11.0, 11.6))[0]
        self.assertAlmostEqual(c["ca"], 10.6 + 0.15)
        self.assertAlmostEqual(c["tom"], 10.6 + 0.02)
        self.assertAlmostEqual(c["cb"], 12.0 - 0.10)
        self.assertAlmostEqual(c["tom_ini"], 12.0 - 0.02)
        self.assertLess(c["gravado"], 0.05)

    def test_pausa_gravada_comprida_nao_precisa_de_tom(self):
        db = np.full(3000, -10.0, dtype=np.float32)
        db[1060:1100] = -60.0
        db[1140:1200] = -60.0
        db[1060 + 100:1200] = -60.0
        c = self._cortes(db, (10.6, 12.0))[0]
        self.assertIsNone(c["tom"])
        self.assertIsNone(c["tom_ini"])

    def test_ponto_no_meio_de_palavra_para_a_montagem_e_diz_o_conserto(self):
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, "trecho 1: o recorte comeca em 00:11.45 .*meio de uma palavra"):
            self._cortes(np.full(3000, -10.0, dtype=np.float32), (11.45, 12.0))

    def test_colado_emenda_no_meio_do_som_sem_folga_nem_tom(self):
        from scripts.video.montar import recorte_interno
        bruto = _trecho(cortar=[[10.3, 10.35, "colado"], [11.0, 11.6]])
        t = _trecho(cortar=recorte_interno.ler(0, bruto), colados=recorte_interno.colados(bruto))
        self.assertEqual(t["cortar"], [(10.3, 10.35), (11.0, 11.6)])
        self.assertEqual(t["colados"], [(10.3, 10.35)])
        c = recorte_interno.cortes(self._P(np.full(3000, -10.0, dtype=np.float32)), t, (9.9, 20.1), _quietos)[0]
        self.assertEqual((c["ca"], c["cb"], c["tom"], c["tom_ini"]), (10.3, 10.35, None, None))
        self.assertIn("emenda colada", recorte_interno.descrever(self._P(np.full(3000, -10.0, dtype=np.float32)), {**t, "cena": 1, "cortar": [(10.3, 10.35)]}, [c])[0])

    def test_colado_so_com_a_palavra_certa(self):
        from scripts.video.montar import recorte_interno
        from scripts.video.montar.base import ErroDeMontagem
        with self.assertRaisesRegex(ErroDeMontagem, "colado"):
            recorte_interno.ler(0, _trecho(cortar=[[11.0, 11.6, "colar"]]))

    def test_o_recorte_tira_as_palavras_da_legenda_e_das_medidas(self):
        from scripts.video.montar import recorte_interno
        ws = recorte_interno.sem_as_cortadas(_palavras(), [(11.0, 11.6)])
        self.assertEqual([w["w"] for w in ws], ["one", "two"])

    def test_juntar_deixa_o_recorte_no_lugar_do_corte_automatico_que_ele_cobre(self):
        from scripts.video.montar import recorte_interno
        meu = {"de": 11.0, "ate": 12.0, "ca": 11.3, "cb": 11.85}
        lista = recorte_interno.juntar([(11.1, 11.2, "h"), (15.0, 15.4, "f")], [meu])
        self.assertEqual([(c[2], c[0]) for c in lista], [("r", 11.3), ("f", 15.0)])


@exige_numpy
class CabecaCompletadaComTomDeSala(unittest.TestCase):
    def _cena(self, db_sala=-58.3):
        rng = np.random.default_rng(7)
        mic = rng.normal(0, 40, 20 * SR)
        voz = 8000 * np.sin(2 * np.pi * 220.5 * np.arange(5 * SR) / SR)
        mic[:5 * SR] = voz
        mic = mic.clip(-32768, 32767).astype(np.int16)
        db = np.full(2000, db_sala, dtype=np.float32)
        db[:500] = -15.3
        P = SimpleNamespace(pd=_pd(), fontes={"a": _fonte(db, [])}, trechos=[{}])
        return P, {"fonte": "a", "f0": 0, "n": 30, "tom_antes": 0.45 + 0.015, "k": 0}, mic

    def _peca(self, vezes=None):
        from scripts.video.montar import som
        P, peca, mic = self._cena()
        sala = som.tom_de_sala
        with ExitStack() as pilha:
            pilha.enter_context(redirect_stdout(io.StringIO()))
            if vezes is not None:
                pilha.enter_context(mock.patch.object(som, "tom_de_sala", side_effect=lambda *a: sala(*a) * vezes))
            x = som._peca_de_voz(P, peca, mic)
        return P, peca, mic, x

    def test_cabeca_com_tom_de_sala_do_mesmo_volume_e_sem_clique_passa(self):
        from scripts.video.montar.emenda import borda_da_cabeca, conferir_cabeca
        P, peca, mic, x = self._peca()
        i1, larg = borda_da_cabeca(P, peca, len(x))
        self.assertLess(float(np.abs(x[:i1]).max()), 0.01)
        self.assertGreater(float(np.abs(x[i1 + larg:]).max()), 0.2)
        medida = conferir_cabeca(P, peca, x, mic)
        self.assertLess(abs(medida["tom"] - medida["sala"]), 6.0)

    def _passa_com_estalo(self, valor):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.emenda import borda_da_cabeca, conferir_cabeca
        P, peca, mic, x = self._peca()
        i1, larg = borda_da_cabeca(P, peca, len(x))
        x[i1 + larg // 2] += valor
        try:
            conferir_cabeca(P, peca, x, mic)
        except ErroDeMontagem:
            return False
        return True

    def test_mutante_tom_de_sala_com_volume_que_nao_casa_ou_com_clique_reprova(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.emenda import conferir_cabeca
        P, peca, mic, x = self._peca()
        medida = conferir_cabeca(P, peca, x, mic)
        self.assertLessEqual(medida["emenda"], medida["aceito"])
        P, peca, mic, x = self._peca(vezes=8.0)
        with self.assertRaisesRegex(ErroDeMontagem, "recorte por dentro \\(cabeca\\): o tom de sala que completa a cabeca esta em .* dB e a sala em volta em .* dB"):
            conferir_cabeca(P, peca, x, mic)
        limite = 0.0077
        self.assertTrue(self._passa_com_estalo(0.5 * limite))
        self.assertFalse(self._passa_com_estalo(1.5 * limite))

    def test_mutante_tom_de_sala_de_silencio_digital_reprova(self):
        from scripts.video.montar import som
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.emenda import borda_da_cabeca, conferir_cabeca
        P, peca, mic = self._cena(db_sala=-120.0)
        x = som._peca_de_voz(P, peca, mic)
        i1 = borda_da_cabeca(P, peca, len(x))[0]
        self.assertGreater(float(10 * np.log10(np.mean(x[:i1] ** 2) + 1e-12)), -100.0)
        self.assertLess(maior_digital(x), int(0.1 * SR))
        conferir_cabeca(P, peca, x, mic)
        P, peca, mic, x = self._peca()
        x[:borda_da_cabeca(P, peca, len(x))[0]] = 0.0
        with self.assertRaisesRegex(ErroDeMontagem, "recorte por dentro \\(cabeca\\): o tom de sala que completa a cabeca esta em -120.0 dB, silencio digital"):
            conferir_cabeca(P, peca, x, mic)
