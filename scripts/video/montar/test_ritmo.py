import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from statistics import median
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy


def _pd():
    from scripts.video.montar import padrao
    return padrao.carregar()


def _fala(ppm, palavras=100, t0=0.0):
    dur = 60.0 / ppm
    return [{"w": f"w{i}", "s": t0 + i * dur, "e": t0 + (i + 1) * dur} for i in range(palavras)]


def _P(*trechos, pasta="."):
    falas = [f for _, f, *_ in trechos]
    cenas = [c[0] if c else 1 for _, _, *c in trechos]
    return SimpleNamespace(pd=_pd(), trab=Path(pasta), palavras_do=lambda t: falas[t["i"]],
                           trechos=[{"i": i, "cena": cenas[i], "inicio": float(i), "velocidade": v} for i, (v, *_) in enumerate(trechos)])


def _ppm_finais(P, vels):
    from scripts.video.montar.ritmo import _por_trecho
    return _por_trecho(P, vels)


@exige_numpy
class RitmoDoPlano(unittest.TestCase):
    def test_mutante_a_conta_usa_a_velocidade_de_cada_trecho(self):
        from scripts.video.montar.ritmo import palavras_por_minuto, regra_ritmo
        lento, rapido = _P((0.95, _fala(167))), _P((1.2, _fala(167)))
        self.assertEqual((palavras_por_minuto(lento), palavras_por_minuto(rapido)), (159, 200))
        self.assertEqual(regra_ritmo(lento)[0], [])
        self.assertIn("200 palavras por minuto", regra_ritmo(rapido)[0][0])

    def test_o_teto_e_185_por_trecho_e_185_passa(self):
        from scripts.video.montar.ritmo import regra_ritmo
        self.assertEqual(regra_ritmo(_P((1.0, _fala(185))))[0], [])
        self.assertEqual(len(regra_ritmo(_P((1.0, _fala(186))))[0]), 2)

    def test_mutante_um_trecho_rapido_reprova_mesmo_com_a_media_baixa(self):
        from scripts.video.montar.ritmo import regra_ritmo
        P = _P((1.0, _fala(120), 1), (1.0, _fala(120), 1), (1.0, _fala(120), 1), (1.0, _fala(190), 2))
        viol = regra_ritmo(P)[0]
        self.assertIn("trecho 4 (cena 2)", viol[0])
        self.assertEqual(len(viol), 2)

    def test_mutante_pausa_longa_nao_conta_como_fala(self):
        from scripts.video.montar.ritmo import palavras_por_minuto
        com_pausa = _fala(200, 10) + _fala(200, 10, t0=8.0)
        self.assertEqual(palavras_por_minuto(_P((1.0, com_pausa))), 200)

    def test_trecho_sem_palavras_nao_quebra(self):
        from scripts.video.montar.ritmo import regra_ritmo
        self.assertEqual(regra_ritmo(_P((1.0, [])))[0], [])

    def test_o_relatorio_traz_a_tabela_das_velocidades_propostas(self):
        from scripts.video.montar.ritmo import regra_ritmo, texto_do_ritmo
        texto = "\n".join(texto_do_ritmo(regra_ritmo(_P((1.09, _fala(120), 1), (1.09, _fala(190), 2)))))
        self.assertIn("| 1 | 1 | 120 | 1.09 | 1.30 * |", texto)
        self.assertIn("| 2 | 2 | 190 | 1.09 | 0.94 * |", texto)


@exige_numpy
class ProporVelocidades(unittest.TestCase):
    def _propostas(self, *trechos):
        from scripts.video.montar.ritmo import propor
        return [r["proposta"] for r in propor(_P(*trechos))["trechos"]]

    def test_mutante_quanto_mais_lenta_a_fala_mais_rapido_o_trecho_ate_1_30(self):
        self.assertEqual(self._propostas((1.09, _fala(100), 1), (1.09, _fala(140), 2), (1.09, _fala(190), 3), (1.09, _fala(190), 4), (1.09, _fala(190), 5)), [1.3, 1.28, 0.94, 0.94, 0.94])

    def test_mutante_nenhum_trecho_passa_de_185_depois_de_acelerar(self):
        trechos = [(1.09, _fala(p), i + 1) for i, p in enumerate((90, 120, 150, 175, 185, 200, 230))]
        P = _P(*trechos)
        vels = self._propostas(*trechos)
        for ppm in _ppm_finais(P, vels):
            self.assertLessEqual(ppm, 185)
        self.assertLessEqual(max(vels), 1.3)

    def test_mutante_a_mediana_fica_ate_1_12_e_so_baixa_o_necessario(self):
        trechos = [(1.09, _fala(p), i + 1) for i, p in enumerate((100, 110, 120, 130, 160))]
        vels = self._propostas(*trechos)
        self.assertLessEqual(median(vels), 1.12 + 1e-9)
        self.assertEqual(vels, [1.3, 1.3, 1.12, 1.12, 1.12])

    def test_mutante_degrau_de_ate_0_08_entre_vizinhos_da_mesma_cena(self):
        vels = self._propostas((1.09, _fala(100), 1), (1.09, _fala(190), 1), (1.09, _fala(100), 1))
        self.assertEqual(vels, [1.02, 0.94, 1.02])
        for a, b in zip(vels, vels[1:]):
            self.assertLessEqual(abs(b - a), 0.08 + 1e-9)

    def test_degrau_so_baixa_e_nunca_estoura_o_teto_de_palavras(self):
        trechos = [(1.09, _fala(p), 1) for p in (100, 160, 100, 190, 120)]
        P = _P(*trechos)
        vels = self._propostas(*trechos)
        self.assertTrue(all(p <= 185 for p in _ppm_finais(P, vels)))
        self.assertTrue(all(abs(b - a) <= 0.08 + 1e-9 for a, b in zip(vels, vels[1:])))

    def test_na_troca_de_cena_o_degrau_e_livre(self):
        self.assertEqual(self._propostas((1.09, _fala(100), 1), (1.09, _fala(190), 2)), [1.3, 0.94])

    def test_o_comando_grava_os_ajustes_e_a_tabela(self):
        from scripts.video.montar.ritmo import ritmo
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()) as saida:
            self.assertEqual(ritmo(_P((1.09, _fala(190), 1), pasta=pasta)), 0)
            gravado = json.loads((Path(pasta) / "ritmo.json").read_text(encoding="utf-8"))
        self.assertEqual(gravado["ajustes"], [{"trecho": 1, "inicio": 0.0, "muda": {"velocidade": 0.94}}])
        self.assertEqual(gravado["trechos"][0]["proposta"], 0.94)
        self.assertIn("palavras por minuto hoje", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
