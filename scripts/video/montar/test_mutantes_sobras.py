import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.parte_de_teste import fonte, medidas, nivel, palavra, parte, trecho


def _w(texto, t, **mais):
    return {"w": texto, "n": texto.lower().strip(".,?!"), "s": t, "e": t + 0.3, "t": t, "k": 0, "peca": 0, **mais}


def _seg(f0=0, n=60, t=0.0, **mais):
    return {"k": 0, "f0": f0, "n": n, "t": t, "fonte": "a", "cena": 1, "tela": "camera", **mais}


def _sem_velocidade():
    return mock.patch("scripts.video.montar.fala_final.saida", side_effect=lambda P, t: t)


@exige_numpy
class SobrasDaFala(unittest.TestCase):
    def _reinicios(self, *ws):
        from scripts.video.montar.fala_final import reinicios
        with _sem_velocidade():
            return reinicios(None, list(ws))

    def test_repeticoes_que_se_sobrepoem_contam_uma_vez_so(self):
        self.assertEqual(len(self._reinicios(*[_w("sim", i * 0.5, peca=i) for i in range(3)])), 1)
        self.assertEqual(len(self._reinicios(*[_w("sim", i * 0.5, peca=i) for i in range(4)])), 1)

    def test_prefixo_sobreposto_em_outra_peca_ainda_e_reinicio(self):
        self.assertEqual(len(self._reinicios(_w("com", 0.0), _w("comum", 0.1, peca=1))), 1)

    def test_bloco_com_sinal_sem_letra_nao_e_repeticao(self):
        ws = [_w("ja", 0.0), _w("-", 0.5, n=""), _w("ja", 1.0, peca=1), _w("-", 1.5, n="", peca=1)]
        self.assertEqual(self._reinicios(*ws), [])

    def _fluxo(self, palavras, segs, *falas):
        from scripts.video.montar.fala_final import fluxo
        P = parte([trecho(0, inicio=0.0, fim=3.0)], fontes={"a": fonte(nivel(6.0, *falas), palavras)})
        return [w["w"] for w in fluxo(P, segs)]

    def test_exatamente_metade_dentro_da_peca_entra(self):
        self.assertEqual(self._fluxo([palavra("meia", 0.75, 1.25)], [_seg(f0=30)], (0.0, 3.0)), ["meia"])

    def test_a_voz_e_procurada_so_no_tempo_da_palavra(self):
        self.assertEqual(self._fluxo([palavra("muda", 0.5, 0.9)], [_seg(n=90)], (2.0, 2.5)), [])

    def _silencios(self, db, segs, ws=(), ancoras=(), **regras):
        from scripts.video.montar.fala_final import silencios
        P = parte([trecho(0), trecho(1)], fontes={"a": fonte(db)})
        for nome, valor in regras.items():
            setattr(P.pd.regras, nome, valor)
        with mock.patch("scripts.video.montar.fala_final.marcas_do_roteiro", return_value=[(1, "âncora", a) for a in ancoras]), _sem_velocidade():
            return silencios(P, segs, list(ws))[0]

    def test_ancora_que_comeca_junto_com_o_silencio_tambem_vale(self):
        db = nivel(30.0, (0.0, 1.0), (2.5, 5.0))
        self.assertEqual(self._silencios(db, [_seg(n=150)], [_w("grande.", 1.0)], ["grande"]), [])

    def test_silencio_dentro_da_segunda_peca(self):
        db = nivel(30.0, (0.0, 3.0), (4.5, 8.0))
        segs = [_seg(n=60), _seg(f0=60, n=120, t=2.0, k=1)]
        self.assertEqual(self._silencios(db, segs), ["00:03.00: 1.50 s de silêncio (o limite é 1.00 s) entre os trechos 2 e 2"])

    def test_o_tom_de_sala_conta_a_partir_do_tom_numa_peca_que_nao_comeca_no_zero(self):
        db = nivel(30.0, (0.0, 30.0 - 4.0))
        segs = [_seg(f0=90, n=60, tom=4.0), _seg(f0=200, n=60, t=2.0)]
        self.assertEqual(self._silencios(db, segs, silencio_na_frase=0.5),
                         ["00:01.00: 1.00 s de silêncio (o limite é 0.50 s) entre os trechos 1 e 1"])


@exige_numpy
class SobrasDoPlano(unittest.TestCase):
    def test_silencio_curto_depois_de_som_nao_para_a_busca(self):
        from scripts.video.montar.plano import quietos
        db = nivel(3.0, (0.0, 0.5), (0.55, 1.0), (2.0, 3.0))
        self.assertEqual(quietos(db, -40.0, (0.0, 3.0), 0.2), [(1.0, 2.0)])


@exige_numpy
class SobrasDasRegras(unittest.TestCase):
    def test_o_ultimo_trecho_nao_tem_emenda_para_a_tentativa_seguinte(self):
        from scripts.video.montar.regras import regra_folga
        t = trecho(0, fim=2.2, emenda=",")
        P = parte([t], [medidas(t, fim_som=2.0, som_antes=0.0)])
        seg = {"k": 0, "f0": 0, "n": 66, "fim": ".", "pre": 0.1}
        with mock.patch("scripts.video.montar.regras.plano", return_value=([seg], 9.0)):
            _, linhas, _ = regra_folga(P)
        self.assertNotIn("emenda entre tentativas", linhas[2])


if __name__ == "__main__":
    unittest.main()
