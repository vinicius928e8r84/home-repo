import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.parte_de_teste import parte, trecho


@exige_numpy
class SobrasDoZoom(unittest.TestCase):
    def test_a_primeira_peca_nao_olha_para_a_ultima(self):
        from scripts.video.montar.plano import _troca_o_zoom
        rt = SimpleNamespace(min_plano=1.0, min_resto=1.0)
        resto = {(0, 1): 9.0}
        for fim in ("!", "f"):
            segs = [{"j": 1, "k": 0, "fim": "."}, {"j": 2, "k": 0, "fim": fim}]
            self.assertFalse(_troca_o_zoom(segs, 0, (9.0, resto), rt))


@exige_numpy
class SobrasDoPlanoInteiro(unittest.TestCase):
    def test_o_plano_chama_a_cobertura_com_as_pecas(self):
        from scripts.video.montar import plano as modulo
        P = parte([trecho(0)], _plano=None)
        with mock.patch.object(modulo, "_pecas_do_trecho", return_value=[{"k": 0}]), mock.patch.object(modulo, "_zoom_e_tempo", return_value=2.0), \
                mock.patch("scripts.video.montar.cobertura.cobrir") as cobrir, mock.patch("scripts.video.montar.motion_plano.animar"):
            modulo.plano(P)
        cobrir.assert_called_once_with(P, [{"k": 0}])

    def test_o_resumo_conta_pausas_cenas_em_ordem_e_tomadas(self):
        from scripts.video.montar import plano as modulo
        P = parte([trecho(0, cena=1), trecho(1, cena=2), trecho(2, cena=2)])
        P.fontes = {}
        segs = [{"cena": 2, "t": 5.0, "fim": "h"}, {"cena": 1, "t": 0.0, "fim": "f"}, {"cena": 1, "t": 1.0, "fim": "f!"}, {"cena": 1, "t": 2.0, "fim": "."}]
        with mock.patch("scripts.video.montar.velocidade.saida", side_effect=lambda P, t: t), mock.patch("scripts.video.montar.velocidade.uniforme", return_value=None), \
                mock.patch.object(modulo.recorte_interno, "cortes"), mock.patch.object(modulo.recorte_interno, "descrever", return_value=[]), \
                mock.patch.object(modulo, "dizer") as dizer:
            modulo._descrever(P, segs, 9.0)
        linhas = [c.args[0] for c in dizer.call_args_list]
        self.assertIn("1 hesitacoes", linhas[1])
        self.assertIn("e 2 fins de frase", linhas[1])
        self.assertEqual([(x.split()[1], x.split()[-2]) for x in linhas[2:]], [("1", "1"), ("2", "2")])


@exige_numpy
class SobrasDoRitmo(unittest.TestCase):
    def _maior(self, limite):
        from scripts.video.montar.ritmo import _maior_que_cabe
        with mock.patch("scripts.video.montar.ritmo.cabe", side_effect=lambda ppm, v, teto: v <= limite):
            return _maior_que_cabe(200.0, 185.0)

    def test_a_maior_velocidade_que_cabe_sobe_e_desce_ate_a_regra(self):
        self.assertEqual([self._maior(x) for x in (0.97, 0.80, 0.0, -1.0)], [97, 80, 0, 0])


if __name__ == "__main__":
    unittest.main()
