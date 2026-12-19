import random
import unittest

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_ritmo import _fala, _P


def _vels(P):
    from scripts.video.montar.ritmo import velocidades_propostas
    vels, _ = velocidades_propostas(P)
    for t, v in zip(P.trechos, vels):
        t["velocidade"] = v
    return vels


def _violacoes_6_e_7(P):
    from scripts.video.montar.aceleracao import regra_aceleracao
    from scripts.video.montar.ritmo import regra_ritmo
    return regra_aceleracao(P)[0] + regra_ritmo(P)[0]


def _lote(ppms, cenas=None):
    return _P(*[(1.09, _fala(p), 1 if cenas is None else cenas[i]) for i, p in enumerate(ppms)])


@exige_numpy
class OPropostoPassaNasRegras6E7(unittest.TestCase):
    def test_mutante_exatamente_185_por_minuto_passa_na_regra_7(self):
        for centesimo in range(100, 109):
            ppm = 185 / (centesimo / 100)
            for desvio in (0, 1e-9, -1e-9, 3e-7, -3e-7, 1e-6, -1e-6):
                P = _lote([ppm + desvio])
                _vels(P)
                self.assertEqual(_violacoes_6_e_7(P), [], f"{ppm + desvio} palavras por minuto")

    def test_mutante_o_piso_arredonda_para_baixo_o_que_cabe(self):
        from scripts.video.montar.ritmo import velocidades_minimas
        self.assertEqual(velocidades_minimas(_lote([185 / 1.0675])), [1.06])
        self.assertEqual(velocidades_minimas(_lote([185 / 1.0799999])), [1.07])
        self.assertEqual(velocidades_minimas(_lote([185 / 1.08])), [1.08])
        self.assertEqual(velocidades_minimas(_lote([185 / 1.0800000004])), [1.08])

    def test_mutante_o_centesimo_que_a_divisao_perde_volta_ao_piso(self):
        from scripts.video.montar.ritmo import velocidades_minimas
        self.assertEqual(velocidades_minimas(_lote([172.89719626168244])), [1.07])

    def test_mutante_o_piso_nunca_deixa_passar_do_teto_por_um_triz(self):
        from scripts.video.montar.ritmo import cabe, velocidades_minimas
        ppm = 176.1905
        piso = velocidades_minimas(_lote([ppm]))[0]
        self.assertTrue(cabe(ppm, piso, 185))
        self.assertFalse(cabe(ppm, piso + 0.01, 185))

    def test_mutante_degrau_igual_ao_maximo_passa_e_acima_reprova(self):
        from scripts.video.montar.aceleracao import degraus_altos
        vels = [(1, 1, 1.17), (2, 1, 1.25)]
        self.assertEqual(degraus_altos(vels, 0.08), [])
        self.assertEqual(len(degraus_altos([(1, 1, 1.17), (2, 1, 1.2501)], 0.08)), 1)
        self.assertEqual(degraus_altos([(1, 1, 1.25), (2, 1, 1.17)], 0.08), [])

    def test_mutante_o_degrau_proposto_chega_ao_maximo_sem_reprovar(self):
        P = _lote([120, 100, 100, 100], [1, 1, 1, 1])
        vels = _vels(P)
        passos = [round(abs(b - a), 2) for a, b in zip(vels, vels[1:])]
        self.assertLessEqual(max(passos), 0.08)
        self.assertEqual(_violacoes_6_e_7(P), [])

    def test_mutante_ritmo_devolvido_a_regras_nao_da_violacao_em_dados_sortidos(self):
        sorteio = random.Random(7)
        for _ in range(150):
            n = sorteio.randint(1, 14)
            ppms = [185 / (sorteio.randint(100, 130) / 100 + sorteio.choice((0, 1e-7, -1e-7, 3e-7, -3e-7, 0.004, -0.004))) if sorteio.random() < .5 else sorteio.uniform(90, 230) for _ in range(n)]
            P = _lote(ppms, [sorteio.choice((1, 1, 2)) for _ in range(n)])
            _vels(P)
            self.assertEqual(_violacoes_6_e_7(P), [], ppms)
