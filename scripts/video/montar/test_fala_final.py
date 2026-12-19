import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy


def _pd(**regras):
    from scripts.video.montar import padrao
    pd = padrao.carregar()
    for k, v in regras.items():
        setattr(pd.regras, k, v)
    return pd


def _P(trechos=None, **regras):
    return SimpleNamespace(pd=_pd(**regras), trechos=trechos or [{"i": 0, "cena": 1, "velocidade": 1.0}], cfg={})


def _w(texto, t, k=0, peca=0):
    from scripts.video.montar.base import norm
    return {"w": texto, "n": norm(texto), "s": t, "e": t + 0.3, "t": t, "peca": peca, "k": k}


@exige_numpy
class ReinicioDeFala(unittest.TestCase):
    def _achados(self, palavras):
        from scripts.video.montar.fala_final import reinicios
        return reinicios(_P(), palavras)

    def test_mutante_palavra_repetida_e_recomeco_de_prefixo_reprovam(self):
        self.assertEqual(self._achados([_w("a", 0), _w("the", 1, 0, 0), _w("the", 2, 1, 1), _w("end", 3, 1, 1)])[0][:6], "00:01.")
        self.assertEqual(len(self._achados([_w("with,", 1, 3, 0), _w("without", 2, 3, 1)])), 1)
        self.assertIn("reinício “with,” → “without”", self._achados([_w("with,", 1, 3, 0), _w("without", 2, 3, 1)])[0])
        achado = self._achados([_w("a", 0, 5, 0), _w("software", 1, 5, 0), _w("a", 2, 5, 1), _w("software", 3, 5, 1)])
        self.assertEqual(len(achado), 1)
        self.assertIn("a software", achado[0])

    def test_o_que_e_normal_nao_reprova(self):
        self.assertEqual(self._achados([_w("no.", 1, 0, 0), _w("no", 2, 1, 1)]), [])
        self.assertEqual(self._achados([_w("so", 1, 0, 0), _w("so", 1.1, 0, 0)]), [])
        self.assertEqual(self._achados([_w("is", 1, 0, 0), _w("island", 2, 1, 1)]), [])
        self.assertEqual(self._achados([_w("the", 1, 0, 0), _w("then", 2, 0, 0)]), [])
        self.assertEqual(self._achados([_w("with", 1, 0, 0), _w("without", 1.1, 0, 0)]), [])


@exige_numpy
class RitmoDoTrecho(unittest.TestCase):
    def _achados(self, ppm_do_ultimo, vel=1.0, **regras):
        from scripts.video.montar.fala_final import ritmo
        trechos = [{"i": i, "cena": 1, "velocidade": vel if i == 6 else 1.0} for i in range(7)]
        pal = []
        for k in range(7):
            gap = 60.0 / (ppm_do_ultimo if k == 6 else 180.0)
            pal += [{"w": "x", "t": 100.0 * k + j * gap, "e": 100.0 * k + j * gap + gap, "k": k} for j in range(8)]
        P = _P(trechos, **regras)
        with mock.patch("scripts.video.montar.fala_final.palavras_em", return_value=pal), mock.patch("scripts.video.montar.fala_final.saida", side_effect=lambda P, t: t):
            return ritmo(P, [])

    def test_mutante_trecho_lento_ou_rapido_demais_reprova_e_diz_a_aceleracao(self):
        self.assertEqual(self._achados(180.0)[0], [])
        self.assertEqual(self._achados(125.0)[0], [])
        achado = self._achados(110.0, vel=1.1)[0]
        self.assertEqual(len(achado), 1)
        self.assertIn("trecho 7", achado[0])
        self.assertIn("lento demais", achado[0])
        self.assertIn("aceleração que o levaria à mediana é 1.8", achado[0])
        self.assertIn("110 palavras por minuto", achado[0])
        self.assertEqual(self._achados(330.0)[0][0].count("rápido demais"), 1)
        self.assertEqual(self._achados(330.0, ppm_maximo=2.0)[0], [])
        self.assertEqual(len(self._achados(125.0, ppm_minimo=0.8)[0]), 1)


@exige_numpy
class FimDoTexto(unittest.TestCase):
    def test_o_texto_lista_as_cinco_regras_e_conta_as_violacoes(self):
        from scripts.video.montar.fala_final import texto_da_fala, total_da_fala
        achados = {"reinicio": ["a"], "ritmo": (["b", "c"], "x"), "frase": [], "troca": [], "fim": ([], "0.1 s")}
        txt = "\n".join(texto_da_fala(achados))
        self.assertEqual(total_da_fala(achados), 3)
        self.assertEqual(txt.count("## Regra"), 5)
        self.assertEqual(txt.count("VIOLAÇÃO"), 3)
        self.assertIn("Medido: 0.1 s.", txt)


@exige_numpy
class SilencioNoCorte(unittest.TestCase):
    def _achados(self, quieto_ate, cena2=1, **regras):
        import numpy as np
        from scripts.video.montar.fala_final import silencios
        db = np.zeros(800)
        db[200:int(quieto_ate * 100)] = -80.0
        P = _P(**regras)
        P.fontes = {"f": SimpleNamespace(db=db)}
        seg = lambda t, f0, n, cena: {"fonte": "f", "f0": f0, "n": n, "t": t, "k": 0, "cena": cena, "tela": "camera"}
        segs = [seg(0.0, 0, 75, 1), seg(2.5, 81, 90, cena2)]
        ws = [{"w": "x", "n": "x", "t": 1.0}]
        with mock.patch("scripts.video.montar.fala_final.saida", side_effect=lambda P, t: t), mock.patch("scripts.video.montar.fala_final.marcas_do_roteiro", return_value=[]):
            return silencios(P, segs, ws)

    def test_mutante_silencio_longo_na_frase_e_na_troca_reprova_cada_um_no_seu_limite(self):
        self.assertEqual(self._achados(3.1), ([], []))
        frase, troca = self._achados(3.4)
        self.assertEqual((len(frase), len(troca)), (1, 0))
        self.assertIn("1.20 s de silêncio (o limite é 1.00 s)", frase[0])
        self.assertEqual(self._achados(3.4, silencio_na_frase=1.5), ([], []))
        self.assertEqual(self._achados(3.0, cena2=2), ([], []))
        frase, troca = self._achados(3.2, cena2=2)
        self.assertEqual((len(frase), len(troca)), (0, 1))
        self.assertIn("com troca de cena ou de tela", troca[0])
        self.assertEqual(self._achados(3.2, cena2=2, silencio_na_troca=1.1), ([], []))

    def test_mutante_as_pausas_que_o_dono_apontou_na_v5_reprovam_rente_ao_limite(self):
        frase, troca = self._achados(3.3)
        self.assertEqual((len(frase), len(troca)), (1, 0))
        self.assertIn("1.10 s de silêncio (o limite é 1.00 s)", frase[0])
        frase, troca = self._achados(3.04, cena2=2)
        self.assertEqual((len(frase), len(troca)), (0, 1))
        self.assertIn("0.84 s de silêncio (o limite é 0.80 s)", troca[0])


@exige_numpy
class FimDoVideo(unittest.TestCase):
    def _achados(self, sobra, **regras):
        from scripts.video.montar.fala_final import fim_do_video
        P = _P(**regras)
        P.medida = lambda t: {"fim_som": 10.0 - sobra}
        segs = [{"k": 0, "f0": 0, "n": 300, "t": 0.0}]
        with mock.patch("scripts.video.montar.fala_final.saida", side_effect=lambda P, t: t):
            return fim_do_video(P, segs)

    def test_mutante_video_que_segue_depois_da_ultima_palavra_reprova(self):
        limite = _P().pd.ritmo.fim_do_video + _P().pd.regras.fim_tolerancia
        self.assertEqual(self._achados(limite - 0.02)[0], [])
        achado = self._achados(limite + 0.2)[0]
        self.assertEqual(len(achado), 1)
        self.assertIn("o vídeo segue", achado[0])
        self.assertEqual(self._achados(limite + 0.2, fim_tolerancia=0.5)[0], [])
